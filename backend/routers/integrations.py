"""Integration status, test-send and outbox endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from backend.models import IntegrationTestRequest, Role
from backend.repositories.audit import AuditRepository
from backend.security import CurrentUser, DbDep
from backend.services.notifications import NotificationService

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


@router.get("/status")
def integration_status(request: Request, user: CurrentUser) -> list[dict]:
    service = NotificationService(request.app.state.db, request.app.state.settings)
    return service.statuses()


@router.post("/test")
def test_integration(body: IntegrationTestRequest, request: Request, conn: DbDep, user: CurrentUser) -> dict:
    if user.role != Role.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Integration tests are admin-only")
    service = NotificationService(conn, request.app.state.settings)
    if body.channel not in service.adapters:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown channel: {body.channel}")
    result = service.notify(body.channel, {"text": body.message, "test": True})
    AuditRepository(conn).log(user.username, "integration.test", "integration", body.channel, result)
    return result


@router.get("/outbox")
def outbox(request: Request, conn: DbDep, user: CurrentUser, limit: int = 100) -> list[dict]:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Outbox is for technicians/admins")
    return NotificationService(conn, request.app.state.settings).outbox(limit)
