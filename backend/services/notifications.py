"""Notification service routing messages through integration adapters.

Every notification is recorded in the outbox with its mode (mock/live) and
delivery outcome, so the UI can show exactly what happened — no invented
successes.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.config import Settings
from backend.integrations.base import record_outbox
from backend.integrations.copilot_studio import CopilotStudioAdapter
from backend.integrations.power_automate import PowerAutomateAdapter
from backend.integrations.power_bi import PowerBIAdapter
from backend.integrations.sharepoint import SharePointAdapter
from backend.integrations.teams import TeamsAdapter


def build_adapters(settings: Settings) -> dict[str, Any]:
    adapters = [
        TeamsAdapter(settings),
        PowerAutomateAdapter(settings),
        SharePointAdapter(settings),
        CopilotStudioAdapter(settings),
        PowerBIAdapter(settings),
    ]
    return {a.channel: a for a in adapters}


class NotificationService:
    def __init__(self, conn: sqlite3.Connection, settings: Settings) -> None:
        self.conn = conn
        self.adapters = build_adapters(settings)

    def notify(self, channel: str, payload: dict[str, Any]) -> dict[str, Any]:
        adapter = self.adapters.get(channel)
        if adapter is None:
            return {"ok": False, "mode": "none", "detail": f"Unknown channel: {channel}"}
        result = adapter.send(payload)
        record_outbox(
            self.conn, channel, result.get("mode", "unknown"), payload,
            status="delivered" if result.get("ok") else "failed",
            error="" if result.get("ok") else result.get("detail", ""),
        )
        return result

    def statuses(self) -> list[dict[str, Any]]:
        return [a.status() for a in self.adapters.values()]

    def outbox(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM notifications_outbox ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
