# Security

## Authentication & sessions

- Passwords: **PBKDF2-HMAC-SHA256, 240 000 iterations, per-user 128-bit salt** (stdlib `hashlib`).
  Nothing plaintext, constant-time comparison (`hmac.compare_digest`).
- Sessions: 256-bit random tokens (`secrets.token_urlsafe`); only the **SHA-256 hash** is stored,
  with an expiry (`EAH_SESSION_TTL_HOURS`, default 12 h). Logout deletes the session server-side.
- Login: uniform "Invalid credentials" error (no username enumeration), rate-limited to
  10 attempts/minute/username.

## Authorization (backend-enforced RBAC)

| Capability | admin | technician | requester |
|---|---|---|---|
| Create ticket | ✅ | ✅ | ✅ (own identifier only) |
| View tickets | all | all | own only |
| Edit / assign / status / classify | ✅ | ✅ | ❌ |
| Start / resume workflows | ✅ | ✅ | ❌ |
| Decide approvals | all checkpoints | triage-review only | ❌ |
| Assistant | ✅ | ✅ | ✅ (rate-limited) |
| CSV export / outbox | ✅ | ✅ | ❌ |
| Audit log / AI metadata / user admin / integration tests | ✅ | ❌ | ❌ |

Checks live in `backend/security.py` dependencies and router guards — **never** in the frontend.
The UI role display is cosmetic; a forged UI cannot bypass the API.

## Input validation & safe errors

- Pydantic schemas at every endpoint: lengths, patterns (`requester_id`), enum allow-lists
  (categories, priorities, teams, statuses), control-character stripping.
- Status transitions validated against an explicit map; illegal transitions → 400.
- SQL is parameterised everywhere; the assistant has **no SQL execution path at all** (fixed
  allow-list of backend functions).
- Unhandled exceptions return a generic 500; details are logged server-side only.

## AI-specific security

- Prompt-injection pattern detection on tickets and assistant questions; flagged content is
  refused (assistant) or routed to mandatory human review (classification).
- Spotlighting + instruction-hierarchy system prompts; untrusted content is data, never commands.
- Strict JSON schema validation of model output (enums, team allow-list, ranges, sizes).
- LLM output can never trigger destructive operations: no tool execution, no account disabling,
  no automatic access provisioning, no employment decisions.
- Provider fallback is flagged; mock output is labelled; failures are never disguised as success.

## Rate limiting

In-memory sliding window per user: global API usage guidance 120/min, assistant 20/min, login
10/min. Practical for a single-process demo; a distributed limiter (Redis) is future work.

## Secrets management

- All secrets via environment / `.env` (git-ignored). `.env.example` has placeholders only.
- No secrets in the database, logs, or API responses (user listings exclude password material).
- Webhook URLs with signatures are treated as secrets (documented in the Power Automate guide).

## Audit & traceability

- `audit_log`: who did what to which entity (auth, tickets, workflows, approvals, integrations, users).
- `ticket_events`: full per-ticket history.
- `workflow_steps`: every attempt with errors and durations.
- `ai_logs`: provider/model/latency/tokens/estimated cost/confidence/acceptance/fallback.
- `notifications_outbox`: every notification with mode and delivery outcome.

## Known limitations (honest list)

- Demo-grade auth: no MFA/SSO, no account lockout policy beyond rate limiting, no password reset flow.
- SQLite file is only as protected as the host filesystem; no encryption at rest.
- In-memory rate limits reset on restart; single-process design.
- CORS is restricted to localhost Streamlit origins; deploy behind TLS and a proper gateway for production.
- Dependency pinning reduces but does not eliminate supply-chain risk; run `pip audit`-style scans in production.