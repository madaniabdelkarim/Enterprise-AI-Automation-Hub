"""AI assistant endpoint (rate-limited, data-grounded)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from backend.ai.provider import build_provider
from backend.models import AssistantAnswer, AssistantQuery
from backend.security import CurrentUser, DbDep
from backend.services.assistant import AssistantService

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


@router.post("/ask", response_model=AssistantAnswer)
def ask(body: AssistantQuery, request: Request, conn: DbDep, user: CurrentUser) -> AssistantAnswer:
    settings = request.app.state.settings
    limiter = request.app.state.rate_limiter
    if not limiter.allow(f"assistant:{user.id}", settings.assistant_rate_limit_per_minute):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Assistant rate limit reached; wait a minute")
    service = AssistantService(conn, settings, provider=build_provider(settings))
    return service.answer(body.question, body.ticket_id)
