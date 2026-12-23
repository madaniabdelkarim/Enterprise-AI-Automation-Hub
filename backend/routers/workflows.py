"""Workflow definition, execution and history endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from backend.models import Role, WorkflowStartRequest
from backend.repositories.tickets import TicketRepository
from backend.repositories.workflows import WorkflowRepository
from backend.security import CurrentUser, DbDep
from backend.workflows.engine import WorkflowEngine

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.get("/definitions")
def list_definitions(request: Request, user: CurrentUser) -> list[dict]:
    engine = WorkflowEngine(request.app.state.db, request.app.state.settings)
    return [d.as_dict() for d in engine.definitions.values()]


@router.post("/start")
def start_workflow(body: WorkflowStartRequest, request: Request, conn: DbDep, user: CurrentUser) -> dict:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only technicians/admins can start workflows")
    engine = WorkflowEngine(conn, request.app.state.settings)
    try:
        return engine.start(body.workflow_key, body.ticket_id, user.username, body.idempotency_key)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc


@router.get("/executions")
def list_executions(
    request: Request, conn: DbDep, user: CurrentUser,
    status_filter: str | None = None, workflow_key: str | None = None, ticket_id: str | None = None,
) -> list[dict]:
    executions = WorkflowRepository(conn).list_executions(
        status=status_filter, workflow_key=workflow_key, ticket_id=ticket_id
    )
    if user.role == Role.requester:
        tickets = TicketRepository(conn)
        executions = [
            e for e in executions
            if e["ticket_id"] and (t := tickets.get(e["ticket_id"])) and t.requester_id == user.username
        ]
    return executions


@router.get("/executions/{execution_id}")
def get_execution(execution_id: str, request: Request, conn: DbDep, user: CurrentUser) -> dict:
    repo = WorkflowRepository(conn)
    execution = repo.get_execution(execution_id)
    if execution is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Execution not found")
    if user.role == Role.requester:
        ticket = TicketRepository(conn).get(execution["ticket_id"] or "")
        if ticket is None or ticket.requester_id != user.username:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your ticket's execution")
    execution["steps"] = repo.steps(execution_id)
    execution["approvals"] = [
        a for a in repo.list_approvals(limit=500) if a["execution_id"] == execution_id
    ]
    return execution


@router.post("/executions/{execution_id}/resume")
def resume_execution(execution_id: str, request: Request, conn: DbDep, user: CurrentUser) -> dict:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only technicians/admins can resume workflows")
    engine = WorkflowEngine(conn, request.app.state.settings)
    try:
        return engine.run(execution_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
