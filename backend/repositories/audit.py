"""Audit trail and AI call metadata logging."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from backend.security import utcnow


class AuditRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def log(self, actor: str, action: str, entity_type: str, entity_id: str, detail: Any = "") -> None:
        if not isinstance(detail, str):
            detail = json.dumps(detail, default=str)
        self.conn.execute(
            "INSERT INTO audit_log (actor, action, entity_type, entity_id, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (actor, action, entity_type, entity_id, detail, utcnow().isoformat()),
        )
        self.conn.commit()

    def recent(self, limit: int = 200, entity_type: str | None = None) -> list[dict[str, Any]]:
        if entity_type:
            rows = self.conn.execute(
                "SELECT * FROM audit_log WHERE entity_type = ? ORDER BY id DESC LIMIT ?", (entity_type, limit)
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


class AILogRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def log(
        self, *, purpose: str, provider: str, model: str, ticket_id: str | None = None,
        latency_ms: int = 0, prompt_tokens: int = 0, completion_tokens: int = 0,
        est_cost_usd: float = 0.0, confidence: float | None = None, accepted: bool = False,
        fallback_used: bool = False, validation_error: str = "",
    ) -> None:
        self.conn.execute(
            """INSERT INTO ai_logs
               (ticket_id, purpose, provider, model, latency_ms, prompt_tokens, completion_tokens,
                est_cost_usd, confidence, accepted, fallback_used, validation_error, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ticket_id, purpose, provider, model, latency_ms, prompt_tokens, completion_tokens,
             est_cost_usd, confidence, int(accepted), int(fallback_used), validation_error, utcnow().isoformat()),
        )
        self.conn.commit()

    def recent(self, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM ai_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> dict[str, Any]:
        row = self.conn.execute(
            """SELECT COUNT(*) AS calls, COALESCE(SUM(latency_ms), 0) AS total_latency,
                      COALESCE(SUM(est_cost_usd), 0) AS total_cost,
                      COALESCE(SUM(fallback_used), 0) AS fallbacks,
                      COALESCE(SUM(accepted), 0) AS accepted,
                      COALESCE(SUM(prompt_tokens + completion_tokens), 0) AS tokens
               FROM ai_logs"""
        ).fetchone()
        return dict(row)
