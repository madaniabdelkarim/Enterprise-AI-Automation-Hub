# API Reference

Base URL: `http://localhost:8000`. Interactive docs: `/docs` (Swagger) · `/openapi.json`.
Auth: `Authorization: Bearer <token>` from `POST /api/auth/login`. All errors return
`{"detail": "..."}` with appropriate status codes; internal details are never leaked.

Roles: **admin** > **technician** > **requester**. Every permission below is enforced server-side.

## Auth

| Method | Path | Roles | Notes |
|---|---|---|---|
| POST | `/api/auth/login` | public | `{username, password}` → `{token, user}`. Rate-limited (10/min/user). Uniform error for unknown user / wrong password. |
| GET | `/api/auth/me` | any | Current user profile. |
| POST | `/api/auth/logout` | any | Deletes the session server-side. |

## Tickets

| Method | Path | Roles | Notes |
|---|---|---|---|
| POST | `/api/tickets` | any | `{title≥5, description≥10, requester_id, category?, priority?}`. Requesters must use their own username as `requester_id`. |
| GET | `/api/tickets` | any | Filters: `status, category, priority, team, q, limit≤500, offset`. Requesters see only their own. |
| GET | `/api/tickets/{id}` | any* | *Requesters: own tickets only. |
| PATCH | `/api/tickets/{id}` | tech/admin | Partial update: title, description, category, priority, assigned_team, resolution_notes. |
| POST | `/api/tickets/{id}/status` | tech/admin | `{status, note}`. Validated against the transition map; illegal → 400. |
| POST | `/api/tickets/{id}/assign` | tech/admin | `{team, note}`; team must be in the allow-list. |
| GET | `/api/tickets/{id}/events` | any* | Per-ticket audit history. |
| POST | `/api/tickets/{id}/classify` | tech/admin | Runs the hybrid classifier, applies category/priority, returns the full result incl. confidence, source, review flag. |

Status transitions: `new→triaged→in_progress→resolved→closed`; `pending_approval` reachable from
triaged/in_progress; `cancelled` from non-terminal states; `resolved→in_progress` (reopen);
`closed`/`cancelled` terminal.

## Workflows

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/api/workflows/definitions` | any | The 3 definitions with step metadata. |
| POST | `/api/workflows/start` | tech/admin | `{workflow_key, ticket_id, idempotency_key?}`. Duplicate key returns the existing execution. |
| GET | `/api/workflows/executions` | any* | Filters: `status_filter, workflow_key, ticket_id`. *Requesters: own tickets only. |
| GET | `/api/workflows/executions/{id}` | any* | Execution + step history + approvals. |
| POST | `/api/workflows/executions/{id}/resume` | tech/admin | Idempotent resume (no-op on terminal states). |

## Approvals

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/api/approvals` | tech/admin | `status_filter=pending`. Technicians see only triage-review checkpoints. |
| POST | `/api/approvals/{id}/decide` | admin (tech for `human_triage_review`) | `{decision: approve\|reject, note}`. Persists decision, resumes the workflow, returns `{approval, execution}`. Already-decided → 400. |

## Assistant

| Method | Path | Roles | Notes |
|---|---|---|---|
| POST | `/api/assistant/ask` | any | `{question, ticket_id?}` → `{answer, intent, facts, sources, ai_generated_text, disclosure}`. Rate-limited (20/min/user). Injection questions refused. No arbitrary SQL — fixed allow-list of backend queries. |

Intents: `top_categories, unresolved, urgent, vpn_causes, summarize, troubleshooting,
resolution_report, workflow_stats, general_overview, refused_injection`.

## Analytics & audit

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/api/analytics/metrics` | any | Filters: `category, priority, team`. Includes time-saved assumptions. |
| GET | `/api/analytics/export.csv` | tech/admin | Full ticket CSV (Power BI ready). |
| GET | `/api/analytics/ai-logs` | admin | AI call metadata + aggregate stats. |
| GET | `/api/analytics/audit` | admin | Audit trail (`entity_type`, `limit`). |

## Integrations

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/api/integrations/status` | any | Mode/configured/setup-hint per adapter. |
| POST | `/api/integrations/test` | admin | `{channel, message?}` → real send result with mode. |
| GET | `/api/integrations/outbox` | tech/admin | Notification history with delivery outcomes. |

## Admin & health

| Method | Path | Roles | Notes |
|---|---|---|---|
| GET | `/api/admin/users` | admin | List users (no password material). |
| POST | `/api/admin/users` | admin | Create user (password ≥ 10 chars, hashed). |
| GET | `/api/health` | public | Status, version, active LLM provider. |

## Example session (curl)

```bash
TOKEN=*** -s localhost:8000/api/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin#Demo2026"}' | python -c "import sys,json;print(json.load(sys.stdin)['token'])")

curl -s localhost:8000/api/tickets -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"VPN not connecting","description":"VPN tunnel times out with error 442 since this morning.","requester_id":"EMP-0001"}'

curl -s localhost:8000/api/workflows/start -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"workflow_key":"standard_support","ticket_id":"TCK-00001"}'
```