"""Persistence for workflow executions, step history and approval checkpoints."""
from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from backend.security import utcnow


class WorkflowRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    # --- executions ---
    def create_execution(
        self, workflow_key: str, ticket_id: str | None, started_by: str,
        idempotency_key: str, context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        existing = self.by_idempotency_key(idempotency_key)
        if existing:
            return existing
        exec_id = f"EXE-{uuid.uuid4().hex[:10].upper()}"
        now = utcnow().isoformat()
        self.conn.execute(
            """INSERT INTO workflow_executions
               (id, workflow_key, ticket_id, status, current_step, idempotency_key, context, started_by, created_at, updated_at)
               VALUES (?, ?, ?, 'pending', '', ?, ?, ?, ?, ?)""",
            (exec_id, workflow_key, ticket_id, idempotency_key, json.dumps(context or {}), started_by, now, now),
        )
        self.conn.commit()
        return self.get_execution(exec_id)  # type: ignore[return-value]

    def by_idempotency_key(self, key: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM workflow_executions WHERE idempotency_key = ?", (key,)).fetchone()
        return dict(row) if row else None

    def get_execution(self, exec_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM workflow_executions WHERE id = ?", (exec_id,)).fetchone()
        return dict(row) if row else None

    def update_execution(self, exec_id: str, **fields: Any) -> None:
        allowed = {"status", "current_step", "context", "error"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if "context" in updates and not isinstance(updates["context"], str):
            updates["context"] = json.dumps(updates["context"])
        assignments = ", ".join(f"{k} = ?" for k in updates)
        self.conn.execute(
            f"UPDATE workflow_executions SET {assignments}, updated_at = ? WHERE id = ?",
            [*updates.values(), utcnow().isoformat(), exec_id],
        )
        self.conn.commit()

    def list_executions(
        self, *, status: str | None = None, workflow_key: str | None = None,
        ticket_id: str | None = None, limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses, params = [], []
        for col, val in (("status", status), ("workflow_key", workflow_key), ("ticket_id", ticket_id)):
            if val:
                clauses.append(f"{col} = ?")
                params.append(val)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.conn.execute(
            f"SELECT * FROM workflow_executions {where} ORDER BY created_at DESC LIMIT ?", [*params, limit]
        ).fetchall()
        return [dict(r) for r in rows]

    # --- steps ---
    def record_step(
        self, execution_id: str, step_name: str, attempt: int, status: str,
        detail: str = "", error: str = "", duration_ms: int | None = None,
    ) -> None:
        now = utcnow().isoformat()
        self.conn.execute(
            """INSERT INTO workflow_steps
               (execution_id, step_name, attempt, status, detail, error, started_at, finished_at, duration_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (execution_id, step_name, attempt, status, detail, error, now, now, duration_ms),
        )
        self.conn.commit()

    def steps(self, execution_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM workflow_steps WHERE execution_id = ? ORDER BY id", (execution_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def completed_step_names(self, execution_id: str) -> set[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT step_name FROM workflow_steps WHERE execution_id = ? AND status = 'completed'",
            (execution_id,),
        ).fetchall()
        return {r["step_name"] for r in rows}

    # --- approvals ---
    def create_approval(self, execution_id: str, ticket_id: str | None, step_name: str, reason: str) -> dict[str, Any]:
        approval_id = f"APR-{uuid.uuid4().hex[:8].upper()}"
        self.conn.execute(
            """INSERT INTO approvals (id, execution_id, ticket_id, step_name, reason, status, requested_at)
               VALUES (?, ?, ?, ?, ?, 'pending', ?)""",
            (approval_id, execution_id, ticket_id, step_name, reason, utcnow().isoformat()),
        )
        self.conn.commit()
        return self.get_approval(approval_id)  # type: ignore[return-value]

    def get_approval(self, approval_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return dict(row) if row else None

    def pending_approval_for_step(self, execution_id: str, step_name: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE execution_id = ? AND step_name = ? AND status = 'pending'",
            (execution_id, step_name),
        ).fetchone()
        return dict(row) if row else None

    def decide_approval(self, approval_id: str, decision: str, decided_by: str, note: str = "") -> dict[str, Any] | None:
        self.conn.execute(
            "UPDATE approvals SET status = ?, decided_by = ?, decided_at = ?, decision_note = ? WHERE id = ?",
            (decision, decided_by, utcnow().isoformat(), note, approval_id),
        )
        self.conn.commit()
        return self.get_approval(approval_id)

    def list_approvals(self, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if status:
            rows = self.conn.execute(
                "SELECT * FROM approvals WHERE status = ? ORDER BY requested_at DESC LIMIT ?", (status, limit)
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM approvals ORDER BY requested_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
