"""The deterministic workflow engine.

Guarantees:
- **State machine**: executions move through explicit statuses
  (pending → running → awaiting_approval → completed / failed / cancelled).
- **Idempotency**: a unique idempotency key prevents duplicate executions;
  completed steps are never re-run when an execution resumes.
- **Retries**: each step has a bounded attempt count with backoff.
- **Human approval checkpoints**: a step can pause the execution until an
  authorized human approves or rejects; the decision is persisted and audited.
- **Execution history**: every attempt is recorded with timing and errors.
- **Audit trail**: state changes are written to the audit log.

The engine is pure Python + SQLite: no external queue, no GPU, runs on 8GB RAM.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.ai.provider import LLMProvider
from backend.config import Settings
from backend.repositories.audit import AILogRepository, AuditRepository
from backend.repositories.tickets import TicketRepository
from backend.repositories.workflows import WorkflowRepository
from backend.services.classification import ClassificationService
from backend.services.notifications import NotificationService

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = {"completed", "failed", "cancelled"}


@dataclass
class StepContext:
    """Everything a step handler may use. ``context`` is persisted after each step."""
    execution: dict[str, Any]
    context: dict[str, Any]
    tickets: TicketRepository
    workflows: WorkflowRepository
    audit: AuditRepository
    classification: ClassificationService
    notifications: NotificationService
    settings: Settings
    actor: str


@dataclass
class StepSpec:
    name: str
    handler: Callable[[StepContext], dict[str, Any]]
    requires_approval: bool = False
    approval_reason: str = ""
    max_attempts: int = 3
    condition: Callable[[dict[str, Any]], bool] | None = None
    description: str = ""


@dataclass
class WorkflowDefinition:
    key: str
    name: str
    description: str
    steps: list[StepSpec] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key, "name": self.name, "description": self.description,
            "steps": [
                {"name": s.name, "description": s.description, "requires_approval": s.requires_approval,
                 "approval_reason": s.approval_reason, "max_attempts": s.max_attempts,
                 "conditional": s.condition is not None}
                for s in self.steps
            ],
        }


class WorkflowEngine:
    def __init__(self, conn: sqlite3.Connection, settings: Settings,
                 provider: LLMProvider | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.conn = conn
        self.settings = settings
        self.tickets = TicketRepository(conn)
        self.workflows = WorkflowRepository(conn)
        self.audit = AuditRepository(conn)
        self.ai_logs = AILogRepository(conn)
        self.classification = ClassificationService(settings, provider, self.ai_logs)
        self.notifications = NotificationService(conn, settings)
        self._sleep = sleep  # injectable for fast tests
        from backend.workflows.definitions import DEFINITIONS
        self.definitions = DEFINITIONS

    # ------------------------------------------------------------------ start
    def start(self, workflow_key: str, ticket_id: str, actor: str,
              idempotency_key: str | None = None) -> dict[str, Any]:
        if workflow_key not in self.definitions:
            raise ValueError(f"Unknown workflow: {workflow_key}")
        if self.tickets.get(ticket_id) is None:
            raise ValueError(f"Unknown ticket: {ticket_id}")
        key = idempotency_key or f"{workflow_key}:{ticket_id}"
        execution = self.workflows.create_execution(workflow_key, ticket_id, actor, key)
        self.audit.log(actor, "workflow.started", "execution", execution["id"],
                       {"workflow": workflow_key, "ticket": ticket_id, "idempotency_key": key})
        return self.run(execution["id"])

    # -------------------------------------------------------------------- run
    def run(self, execution_id: str) -> dict[str, Any]:
        execution = self.workflows.get_execution(execution_id)
        if execution is None:
            raise ValueError(f"Unknown execution: {execution_id}")
        if execution["status"] in TERMINAL_STATUSES:
            return execution  # idempotent no-op

        definition = self.definitions[execution["workflow_key"]]
        context = json.loads(execution["context"] or "{}")
        ctx = StepContext(
            execution=execution, context=context, tickets=self.tickets, workflows=self.workflows,
            audit=self.audit, classification=self.classification, notifications=self.notifications,
            settings=self.settings, actor=execution["started_by"],
        )
        completed = self.workflows.completed_step_names(execution_id)
        self.workflows.update_execution(execution_id, status="running")

        for step in definition.steps:
            if step.name in completed:
                continue  # idempotency: never re-run a completed step
            if step.condition is not None and not step.condition(ctx.context):
                self.workflows.record_step(execution_id, step.name, 1, "skipped", "condition not met")
                continue

            if step.requires_approval:
                approval = self._latest_approval(execution_id, step.name)
                if approval is None:
                    approval = self.workflows.create_approval(
                        execution_id, execution["ticket_id"], step.name, step.approval_reason or step.name
                    )
                    self.audit.log("system", "approval.requested", "approval", approval["id"],
                                   {"execution": execution_id, "step": step.name})
                if approval["status"] == "pending":
                    self.workflows.update_execution(
                        execution_id, status="awaiting_approval", current_step=step.name, context=ctx.context
                    )
                    self.workflows.record_step(execution_id, step.name, 1, "awaiting_approval", approval["id"])
                    return self.workflows.get_execution(execution_id)  # type: ignore[return-value]
                ctx.context["approval_decision"] = approval["status"]
                ctx.context["approval_note"] = approval["decision_note"]
                ctx.context["approval_decided_by"] = approval["decided_by"]

            outcome = self._run_step_with_retries(ctx, step)
            if outcome is None:
                return self.workflows.get_execution(execution_id)  # type: ignore[return-value]
            self.workflows.update_execution(execution_id, current_step=step.name, context=ctx.context)

        self.workflows.update_execution(execution_id, status="completed", current_step="", context=ctx.context)
        self.audit.log("system", "workflow.completed", "execution", execution_id, {"workflow": definition.key})
        return self.workflows.get_execution(execution_id)  # type: ignore[return-value]

    # ---------------------------------------------------------------- helpers
    def _latest_approval(self, execution_id: str, step_name: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE execution_id = ? AND step_name = ? ORDER BY requested_at DESC LIMIT 1",
            (execution_id, step_name),
        ).fetchone()
        return dict(row) if row else None

    def _run_step_with_retries(self, ctx: StepContext, step: StepSpec) -> dict[str, Any] | None:
        execution_id = ctx.execution["id"]
        last_error = ""
        for attempt in range(1, step.max_attempts + 1):
            start = time.perf_counter()
            try:
                detail = step.handler(ctx) or {}
                duration = int((time.perf_counter() - start) * 1000)
                self.workflows.record_step(
                    execution_id, step.name, attempt, "completed",
                    json.dumps(detail, default=str)[:2000], duration_ms=duration,
                )
                return detail
            except Exception as exc:  # noqa: BLE001 - engine must survive step failures
                last_error = f"{type(exc).__name__}: {exc}"[:500]
                duration = int((time.perf_counter() - start) * 1000)
                self.workflows.record_step(
                    execution_id, step.name, attempt, "failed", error=last_error, duration_ms=duration
                )
                logger.warning("Step %s attempt %d failed: %s", step.name, attempt, last_error)
                if attempt < step.max_attempts:
                    self._sleep(0.05 * attempt)  # short backoff; injectable in tests
        self.workflows.update_execution(execution_id, status="failed", error=f"{step.name}: {last_error}")
        self.audit.log("system", "workflow.failed", "execution", execution_id, {"step": step.name, "error": last_error})
        return None
