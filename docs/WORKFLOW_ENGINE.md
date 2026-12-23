# Workflow Engine

The engine (`backend/workflows/engine.py`) is a **deterministic, persisted state machine**. It is
the most important feature of the platform: workflows actually execute, pause for humans, retry,
and leave a complete audit trail.

## Concepts

- **WorkflowDefinition** — a named list of `StepSpec`s (`definitions.py`).
- **StepSpec** — `name`, `handler(ctx)`, optional `condition(ctx_context)`, `requires_approval`,
  `approval_reason`, `max_attempts`.
- **Execution** — one run of a definition against a ticket, persisted in `workflow_executions`.
- **StepContext** — what handlers receive: repositories, services, the mutable `context` dict
  (persisted as JSON after every step), and the acting user.

## Execution states

```
pending → running → completed
                 ↘ awaiting_approval → (human decision) → running → completed
                 ↘ failed   (a step exhausted its retries)
```

`completed`, `failed`, `cancelled` are terminal: calling `run()` on them is an idempotent no-op.

## Guarantees

### Idempotency (two levels)
1. **Execution level**: `idempotency_key` is UNIQUE. Default key is `<workflow>:<ticket>`, so
   double-clicking "Start workflow" returns the existing execution instead of duplicating work.
   Custom keys allow deliberate re-runs.
2. **Step level**: on resume, steps already recorded `completed` are skipped — notifications are
   never sent twice, assignments never applied twice.

### Retries
Each step runs up to `max_attempts` (default 3) with a short backoff (injectable `sleep` for fast
tests). Every attempt is recorded in `workflow_steps` with its error and duration. When attempts
are exhausted the execution becomes `failed` with the last error — visible in Execution History.

### Conditions
`condition(ctx_context)` decides whether a step runs (e.g. provisioning only when
`approval_decision == "approved"`). Skipped steps are recorded as `skipped`, not silently dropped.

### Human approval checkpoints
A step with `requires_approval=True`:
1. Creates an `approvals` row (reason included) if none exists.
2. Sets the execution to `awaiting_approval` and returns — the engine stops, nothing else runs.
3. An authorized human decides via `POST /api/approvals/{id}/decide`
   (admins for manager/security checkpoints; technicians may confirm low-confidence triage).
4. The decision is persisted and audited; the engine resumes, injects
   `approval_decision` / `approval_note` / `approval_decided_by` into the context, and continues.
   Rejection is handled by conditional steps (e.g. closing an access request with a reason).

### Audit trail
`workflow.started`, `approval.requested`, `approval.approve/reject`, `workflow.completed`,
`workflow.failed` are written to `audit_log`; every step attempt is in `workflow_steps`; every
ticket mutation also lands in `ticket_events`.

## The three shipped workflows

### A. `standard_support`
```
validate_input → classify → assess_priority → suggest_team
→ [human_triage_review]  (only if needs_human_review)
→ assign_team → notify_team → resolution_tracking → analytics_snapshot
```

### B. `security_incident`
```
validate_input → classify_security (forces critical + security team)
→ assign_team → notify_security → [security_lead_approval]
→ containment notes / escalation → analytics_snapshot
```

### C. `access_request`
```
validate_input → classify_access → [manager_approval]
→ create_provisioning_task   (if approved — a HUMAN task, never auto-provisioning)
→ close_rejected_request     (if rejected)
→ notify_requester → analytics_snapshot
```

## Adding a new workflow

1. Write handler functions in `steps.py` (small, deterministic, using `StepContext`).
2. Define a `WorkflowDefinition` in `definitions.py` and register it in `DEFINITIONS`.
3. Done — the API (`/api/workflows/definitions`, `/start`), the Designer page and Execution History
   pick it up automatically. Add tests mirroring `tests/test_workflow_engine.py`.

## Testing approach

The engine is tested with an injected no-op `sleep`, scripted flaky handlers, custom definitions
and real SQLite temp databases: retry sequences, failure termination, duplicate-start idempotency,
approval pause/approve/reject/resume, conditional skipping, audit writes and outbox recording.