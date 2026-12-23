# Human Oversight

Human oversight is a structural property of this platform, not a disclaimer. This document maps
every decision class to its control.

## Decision classes and controls

| Decision | Who/what decides | Control |
|---|---|---|
| Ticket category/priority (clear cases) | Deterministic rules | High-confidence threshold; every result logged with source & explanation; editable by technicians |
| Ticket triage (ambiguous cases) | LLM suggestion | Strict JSON validation; confidence threshold; **`human_triage_review` approval checkpoint** pauses the workflow |
| Injection-flagged content | Nobody automatically | Mandatory human review; assistant refuses; LLM bypassed for automated decisions |
| Team assignment | Workflow (from validated suggestion) | Technicians can reassign at any time; full audit trail |
| Security containment / incident resolution | **Security lead (admin)** | `security_lead_approval` checkpoint; rejection escalates instead of resolving |
| Access grants | **Manager (admin)** | `manager_approval` checkpoint; approval creates a *human provisioning task* — the system never provisions access itself |
| Access rejection | Manager | Reason recorded; ticket closed with the reason; requester notified |
| Notifications | Workflow | Outbox records mode + outcome; failures visible, never faked |
| Assistant answers | Backend facts + optional LLM phrasing | Facts from approved queries only; sources shown; AI phrasing disclosed; suggestions labelled |
| Destructive operations (delete/disable) | **Never the AI** | No such capability exists in any handler; prohibited by policy |

## How a checkpoint works (mechanics)

1. A workflow step declares `requires_approval=True` with a reason.
2. The engine persists an `approvals` row, sets the execution to `awaiting_approval`, and stops.
3. The Approvals Center shows the pending item with its reason, ticket and execution context.
4. An authorized human approves/rejects **with a note**; the decision is audited
   (`approval.approve` / `approval.reject`).
5. The engine resumes deterministically; the decision flows into the context and conditional
   steps handle both outcomes (e.g. provisioning task vs rejection closure).

## Oversight of the AI itself

- **Acceptance tracking**: `ai_logs.accepted` records whether a classification was used without
  review; the acceptance rate is on the dashboard.
- **Fallback visibility**: whenever the real provider fails, results are labelled `fallback` and
  routed to human review — degraded mode is never silent.
- **Metadata**: provider, model, latency, tokens, estimated cost per call (admin view).
- **Override**: technicians can re-classify, re-assign, edit and transition any ticket; the AI
  suggestion is never a lock.

## Escalation paths

- Security lead rejects containment → ticket stays open, escalation event recorded, SOC manager
  engaged (documented in resolution notes).
- Manager rejects access → request closed with reason; requester notified via the flow adapter.
- Repeated workflow failures → execution marked `failed` with the exact step and error; visible in
  Execution History for operator intervention.

## Prohibited without human decision (hard rules)

- Disabling accounts, changing permissions, deleting data.
- Any employment-related decision (hiring, firing, promotion, performance evaluation).
- Publishing AI-drafted reports as final without verification (the assistant labels drafts).