"""Ticket persistence, filtering, search and per-ticket audit history."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Any

from backend.models import TicketOut
from backend.security import utcnow


def _row_to_ticket(row: sqlite3.Row) -> TicketOut:
    return TicketOut(
        id=row["id"], title=row["title"], description=row["description"],
        category=row["category"], priority=row["priority"], status=row["status"],
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        resolved_at=datetime.fromisoformat(row["resolved_at"]) if row["resolved_at"] else None,
        assigned_team=row["assigned_team"], requester_id=row["requester_id"],
        resolution_notes=row["resolution_notes"], source=row["source"],
    )


class TicketRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def next_id(self) -> str:
        n = int(self.conn.execute("SELECT COUNT(*) AS n FROM tickets").fetchone()["n"]) + 1
        return f"TCK-{n:05d}"

    def create(
        self, title: str, description: str, requester_id: str, *,
        category: str = "other", priority: str = "medium", source: str = "manual",
        ticket_id: str | None = None, created_at: datetime | None = None,
    ) -> TicketOut:
        ticket_id = ticket_id or self.next_id()
        now = (created_at or utcnow()).isoformat()
        self.conn.execute(
            """INSERT INTO tickets (id, title, description, category, priority, status, created_at, updated_at,
                                    requester_id, source)
               VALUES (?, ?, ?, ?, ?, 'new', ?, ?, ?, ?)""",
            (ticket_id, title, description, category, priority, now, now, requester_id, source),
        )
        self.add_event(ticket_id, requester_id, "created", f"Ticket created via {source}")
        self.conn.commit()
        return self.get(ticket_id)  # type: ignore[return-value]

    def get(self, ticket_id: str) -> TicketOut | None:
        row = self.conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return _row_to_ticket(row) if row else None

    def update_fields(self, ticket_id: str, actor: str, fields: dict[str, Any]) -> TicketOut | None:
        allowed = {"title", "description", "category", "priority", "assigned_team", "resolution_notes"}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get(ticket_id)
        assignments = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values())
        self.conn.execute(
            f"UPDATE tickets SET {assignments}, updated_at = ? WHERE id = ?",
            [*values, utcnow().isoformat(), ticket_id],
        )
        self.add_event(ticket_id, actor, "updated", json.dumps(updates, default=str))
        self.conn.commit()
        return self.get(ticket_id)

    def set_status(self, ticket_id: str, status: str, actor: str, note: str = "") -> TicketOut | None:
        resolved_at = utcnow().isoformat() if status in ("resolved", "closed") else None
        ticket = self.get(ticket_id)
        if ticket and ticket.resolved_at and status in ("resolved", "closed"):
            resolved_at = ticket.resolved_at.isoformat()  # keep first resolution timestamp
        self.conn.execute(
            "UPDATE tickets SET status = ?, updated_at = ?, resolved_at = COALESCE(?, resolved_at) WHERE id = ?",
            (status, utcnow().isoformat(), resolved_at, ticket_id),
        )
        self.add_event(ticket_id, actor, f"status:{status}", note)
        self.conn.commit()
        return self.get(ticket_id)

    def add_event(self, ticket_id: str, actor: str, action: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO ticket_events (ticket_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (ticket_id, actor, action, detail, utcnow().isoformat()),
        )

    def events(self, ticket_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM ticket_events WHERE ticket_id = ? ORDER BY id", (ticket_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def search(
        self, *, status: str | None = None, category: str | None = None, priority: str | None = None,
        team: str | None = None, requester_id: str | None = None, query: str | None = None,
        limit: int = 100, offset: int = 0,
    ) -> list[TicketOut]:
        clauses, params = [], []
        for col, val in (("status", status), ("category", category), ("priority", priority),
                         ("assigned_team", team), ("requester_id", requester_id)):
            if val:
                clauses.append(f"{col} = ?")
                params.append(val)
        if query:
            clauses.append("(title LIKE ? OR description LIKE ? OR id LIKE ?)")
            like = f"%{query}%"
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"SELECT * FROM tickets {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        return [_row_to_ticket(r) for r in rows]

    def count(self, **filters: Any) -> int:
        return len(self.search(limit=100000, **filters))

    def all_rows(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM tickets ORDER BY created_at").fetchall()]
