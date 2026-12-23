# Architecture

## Overview

Enterprise AI Automation Hub is a two-process application:

1. **FastAPI backend** (`backend/`) — all business logic, persistence, security and integrations.
2. **Streamlit frontend** (`frontend/`, `app.py`) — a thin HTTP client; it holds a session token and
   renders data. It contains **no business rules and no permission logic**.

This separation means every important behaviour is testable without a UI, and the frontend can be
replaced (Power Apps, React, mobile) without backend changes.

## Layers

```
routers/        HTTP boundary: validation (Pydantic), RBAC dependencies, safe errors
services/       business logic: classification, assistant, analytics, notifications
workflows/      deterministic orchestration: engine + step handlers + definitions
ai/             provider abstraction, prompts, strict validation, injection guard
repositories/   the ONLY layer that issues SQL (SQLite today, PostgreSQL later)
integrations/   optional Microsoft adapters with mock/live modes
database.py     schema, connections (WAL, foreign keys)
security.py     PBKDF2 hashing, hashed session tokens, role checks, rate limiting
```

Dependency rule: upper layers may call lower layers, never the reverse. Step handlers receive a
`StepContext` with repositories and services — they never open connections themselves.

## Data model (SQLite)

| Table | Purpose |
|---|---|
| `users`, `sessions` | accounts (PBKDF2 hash + salt), hashed bearer tokens with expiry |
| `tickets` | the ticket record (ID, title, description, category, priority, status, team, requester, notes, timestamps) |
| `ticket_events` | per-ticket audit history (created, updated, classified, status changes…) |
| `workflow_executions` | one row per run: status, current step, unique idempotency key, JSON context |
| `workflow_steps` | every attempt of every step: status, error, duration |
| `approvals` | human checkpoints: reason, status, decider, note |
| `ai_logs` | model metadata: provider, model, latency, tokens, estimated cost, confidence, acceptance, fallback |
| `audit_log` | cross-entity security/audit trail |
| `notifications_outbox` | every notification with mode (mock/live) and delivery outcome |

Status transitions are a deterministic map (`models.STATUS_TRANSITIONS`) enforced server-side;
`closed` and `cancelled` are terminal.

## Request lifecycle (example: start a workflow)

1. Streamlit posts `POST /api/workflows/start` with the bearer token.
2. `security.get_current_user` resolves the hashed token → user; role check rejects requesters.
3. `WorkflowEngine.start` creates (or reuses, via idempotency key) an execution row.
4. The engine iterates `StepSpec`s: skip completed steps, evaluate conditions, pause at approval
   checkpoints, run handlers with bounded retries, persist context and step history.
5. Handlers call repositories/services; notifications go through adapters into the outbox.
6. The execution JSON returns to the UI; Execution History renders the persisted step trail.

## Why these choices (8 GB RAM, no GPU, Windows)

- **SQLite + WAL**: zero infrastructure, single file, concurrent reads, safe commits.
- **Pure-Python engine**: no broker/queue/worker processes; synchronous execution is fast enough for
  service-desk volumes and keeps behaviour deterministic and auditable.
- **API-based or mock LLM**: no local model weights, no GPU. The mock provider is deterministic
  keyword logic so demos and tests run offline at zero cost.
- **httpx everywhere**: one HTTP client for the frontend, LLM calls and integrations.
- **pandas/plotly**: analytics computed on demand from real rows; no separate warehouse.

## Evolution path

- **PostgreSQL**: implement the repository interfaces against psycopg/SQLAlchemy; business logic unchanged.
- **Frontend swap**: the OpenAPI schema at `/docs` is the contract (also usable by Power Apps /
  Copilot Studio custom connectors).
- **Scale-out**: move engine execution to a task queue (e.g. arq/Celery) — the persisted state
  machine already supports resume, so workers can pick up paused executions.