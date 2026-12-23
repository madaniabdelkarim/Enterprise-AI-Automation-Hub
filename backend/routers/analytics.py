"""Analytics, audit and AI-metadata endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Query, Request, Response

from backend.models import Role
from backend.repositories.audit import AILogRepository, AuditRepository
from backend.security import CurrentUser, DbDep
from backend.services.analytics import compute_metrics, export_csv

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/metrics")
def metrics(
    request: Request, conn: DbDep, user: CurrentUser,
    category: str | None = None, priority: str | None = None, team: str | None = None,
) -> dict:
    return compute_metrics(conn, category=category, priority=priority, team=team)


@router.get("/export.csv")
def export(conn: DbDep, user: CurrentUser) -> Response:
    if user.role == Role.requester:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_403_FORBIDDEN, "Export is for technicians/admins")
    return Response(content=export_csv(conn), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=tickets_export.csv"})


@router.get("/ai-logs")
def ai_logs(conn: DbDep, user: CurrentUser, limit: int = Query(200, le=1000)) -> dict:
    if user.role != Role.admin:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_403_FORBIDDEN, "AI metadata is admin-only")
    repo = AILogRepository(conn)
    return {"stats": repo.stats(), "recent": repo.recent(limit)}


@router.get("/audit")
def audit(conn: DbDep, user: CurrentUser, limit: int = Query(200, le=1000),
          entity_type: str | None = None) -> list[dict]:
    if user.role != Role.admin:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_403_FORBIDDEN, "Audit log is admin-only")
    return AuditRepository(conn).recent(limit, entity_type)
