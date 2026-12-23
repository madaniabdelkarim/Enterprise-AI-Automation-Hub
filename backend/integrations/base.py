"""Adapter base classes, registry and outbox persistence."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Protocol

from backend.config import PROJECT_ROOT
from backend.security import utcnow

OUTBOX_DIR = PROJECT_ROOT / "data" / "integrations_outbox"


class IntegrationAdapter(Protocol):
    channel: str
    display_name: str

    def is_configured(self) -> bool: ...
    def status(self) -> dict[str, Any]: ...
    def send(self, payload: dict[str, Any]) -> dict[str, Any]: ...


def record_outbox(conn: sqlite3.Connection, channel: str, mode: str, payload: dict,
                  status: str = "recorded", error: str = "") -> int:
    cur = conn.execute(
        """INSERT INTO notifications_outbox (channel, mode, payload, status, error, created_at, delivered_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (channel, mode, json.dumps(payload, default=str), status, error, utcnow().isoformat(),
         utcnow().isoformat() if status == "delivered" else None),
    )
    conn.commit()
    return int(cur.lastrowid or 0)


def write_mock_file(channel: str, payload: dict) -> Path:
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTBOX_DIR / f"{channel}_{utcnow().strftime('%Y%m%d_%H%M%S_%f')}.json"
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return path


def base_status(adapter: IntegrationAdapter, setup_hint: str) -> dict[str, Any]:
    configured = adapter.is_configured()
    return {
        "channel": adapter.channel,
        "display_name": adapter.display_name,
        "mode": "live" if configured else "mock",
        "configured": configured,
        "setup_hint": setup_hint,
        "note": "Live mode requires credentials; mock mode is fully local and always available.",
    }
