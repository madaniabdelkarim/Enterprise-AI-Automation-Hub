"""Ticket management endpoints with backend-enforced RBAC."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, status

from backend.models import (
    STATUS_TRANSITIONS,
    AssignRequest,
    ClassificationResult,
    Role,
    StatusChange,
    TicketCreate,
    TicketOut,
    TicketStatus,
    TicketUpdate,
)
from backend.repositories.audit import AuditRepository
from backend.repositories.tickets import TicketRepository
from backend.security import CurrentUser, DbDep, require_roles
from backend.workflows.engine import WorkflowEngine

router = APIRouter(prefix="/api/tickets", tags=["tickets"])

TechOrAdmin = require_roles(Role.admin, Role.technician)


def _get_ticket_or_404(conn, ticket_id: str) -> TicketOut:
    ticket = TicketRepository(conn).get(ticket_id)
    if ticket is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket not found")
    return ticket


def _check_access(user, ticket: TicketOut) -> None:
    if user.role == Role.requester and ticket.requester_id != user.username:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requesters can only access their own tickets")


@router.post("", response_model=TicketOut, status_code=201)
def create_ticket(body: TicketCreate, request: Request, conn: DbDep, user: CurrentUser) -> TicketOut:
    if user.role == Role.requester and body.requester_id != user.username:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requesters must use their own identifier")
    repo = TicketRepository(conn)
    ticket = repo.create(
        body.title, body.description, body.requester_id,
        category=body.category.value if body.category else "other",
        priority=body.priority.value if body.priority else "medium",
        source="api",
    )
    AuditRepository(conn).log(user.username, "ticket.created", "ticket", ticket.id, {"title": ticket.title})
    return ticket


@router.get("", response_model=list[TicketOut])
def list_tickets(
    conn: DbDep, user: CurrentUser,
    status_filter: str | None = Query(None, alias="status"), category: str | None = None,
    priority: str | None = None, team: str | None = None, q: str | None = None,
    limit: int = Query(100, le=500), offset: int = 0,
) -> list[TicketOut]:
    requester = user.username if user.role == Role.requester else None
    return TicketRepository(conn).search(
        status=status_filter, category=category, priority=priority, team=team,
        requester_id=requester, query=q, limit=limit, offset=offset,
    )


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: str, conn: DbDep, user: CurrentUser) -> TicketOut:
    ticket = _get_ticket_or_404(conn, ticket_id)
    _check_access(user, ticket)
    return ticket


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: str, body: TicketUpdate, conn: DbDep, user: CurrentUser) -> TicketOut:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only technicians/admins can edit tickets")
    ticket = _get_ticket_or_404(conn, ticket_id)
    updates = body.model_dump(exclude_none=True)
    if "assigned_team" in updates:
        from backend.models import TEAMS

        if updates["assigned_team"] not in TEAMS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown team")
    updated = TicketRepository(conn).update_fields(ticket.id, user.username, updates)
    AuditRepository(conn).log(user.username, "ticket.updated", "ticket", ticket.id, updates)
    return updated  # type: ignore[return-value]


@router.post("/{ticket_id}/status", response_model=TicketOut)
def change_status(ticket_id: str, body: StatusChange, conn: DbDep, user: CurrentUser) -> TicketOut:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only technicians/admins can change status")
    ticket = _get_ticket_or_404(conn, ticket_id)
    current = TicketStatus(ticket.status)
    if body.status != current and body.status not in STATUS_TRANSITIONS[current]:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Illegal transition {current.value} → {body.status.value}",
        )
    updated = TicketRepository(conn).set_status(ticket.id, body.status.value, user.username, body.note)
    AuditRepository(conn).log(user.username, "ticket.status", "ticket", ticket.id,
                              {"from": current.value, "to": body.status.value})
    return updated  # type: ignore[return-value]


@router.post("/{ticket_id}/assign", response_model=TicketOut)
def assign_ticket(ticket_id: str, body: AssignRequest, conn: DbDep, user: CurrentUser) -> TicketOut:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only technicians/admins can assign tickets")
    from backend.models import TEAMS

    if body.team not in TEAMS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown team")
    ticket = _get_ticket_or_404(conn, ticket_id)
    updated = TicketRepository(conn).update_fields(ticket.id, user.username, {"assigned_team": body.team})
    TicketRepository(conn).add_event(ticket.id, user.username, "assigned", f"{body.team}. {body.note}")
    conn.commit()
    AuditRepository(conn).log(user.username, "ticket.assigned", "ticket", ticket.id, {"team": body.team})
    return updated  # type: ignore[return-value]


@router.get("/{ticket_id}/events")
def ticket_events(ticket_id: str, conn: DbDep, user: CurrentUser) -> list[dict]:
    ticket = _get_ticket_or_404(conn, ticket_id)
    _check_access(user, ticket)
    return TicketRepository(conn).events(ticket_id)


@router.post("/{ticket_id}/classify", response_model=ClassificationResult)
def classify_ticket(ticket_id: str, request: Request, conn: DbDep, user: CurrentUser) -> ClassificationResult:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only technicians/admins can run classification")
    ticket = _get_ticket_or_404(conn, ticket_id)
    engine = WorkflowEngine(conn, request.app.state.settings)
    result = engine.classification.classify(ticket.title, ticket.description, ticket.id)
    TicketRepository(conn).update_fields(ticket.id, user.username, {
        "category": result.category.value, "priority": result.priority.value,
    })
    TicketRepository(conn).add_event(
        ticket.id, user.username, "classified",
        f"{result.source} → {result.category.value}/{result.priority.value} (confidence {result.confidence:.2f})",
    )
    conn.commit()
    AuditRepository(conn).log(user.username, "ticket.classified", "ticket", ticket.id, result.model_dump(mode="json"))
    return result
