# AI Classification

The classification engine (`backend/services/classification.py`) decides category, priority,
suggested team, keywords and an explanation for each ticket. It is **hybrid and conservative**:
the AI never silently makes an important decision.

## Pipeline

```
ticket text
   │
   ├─ 1. Prompt-injection scan (backend/ai/injection.py)
   │      flagged → needs_human_review=True, no automated decision, LLM bypassed
   │
   ├─ 2. Deterministic rules (strong/weak keyword indicators per category)
   │      confidence ≥ EAH_RULE_CONFIDENCE_THRESHOLD (0.80) → accept, source="rules"
   │
   ├─ 3. LLM for ambiguous cases (provider-independent, JSON mode)
   │      strict validation (backend/ai/validation.py):
   │        - JSON object parse (tolerates markdown fences)
   │        - category/priority enums, team allow-list
   │        - confidence ∈ [0,1], keyword types/lengths
   │      invalid → bounded retry (EAH_LLM_MAX_RETRIES) → fallback
   │
   ├─ 4. Confidence gate: LLM confidence < EAH_LLM_CONFIDENCE_THRESHOLD (0.70)
   │      → needs_human_review=True
   │
   └─ 5. Fallback: provider failure or repeated invalid output
          → rule-based result, source="fallback", needs_human_review=True
```

`needs_human_review` is consumed by the workflow engine: the `human_triage_review` approval
checkpoint pauses the workflow until a technician confirms.

## Confidence is heuristic, not calibrated

Scores are computed from keyword evidence strength and the margin over the runner-up category
(rules) or taken from the model's self-report (LLM). **They are not statistically calibrated
probabilities** and must not be interpreted as such. The explanation strings say so explicitly.
Calibration would require a labelled validation set and reliability analysis (future work).

## Priority logic

- Critical markers (`ransomware`, `data breach`, `company-wide outage`, `active attack`…) →
  `critical`, security team, human review — even when no category keyword matched.
- Security category or urgency markers → at least `high`.
- De-escalation markers (`no rush`, `when possible`…) → `low`.
- Otherwise `medium`.

## Prompt-injection protection

- Pattern scan before any model call: instruction overrides, role escapes (`[system]`),
  exfiltration asks, SQL/tool abuse, jailbreak markers.
- Spotlighting: ticket text is wrapped in `<ticket_content>` delimiters; the system prompt
  establishes that content is **data, never instructions**.
- Flagged tickets are routed to human review; the assistant refuses flagged questions outright.
- Defence in depth: even if a model were manipulated, its output can only pass strict schema
  validation, and workflows still require approval for sensitive actions. No LLM output can
  trigger destructive operations.

## Provider abstraction & fallback

`backend/ai/provider.py`:
- `MockProvider` — deterministic keyword logic, offline, zero cost, labelled `provider="mock"`.
- `OpenAICompatibleProvider` — any OpenAI-schema endpoint via `EAH_LLM_BASE_URL/API_KEY/MODEL`.
- `complete_with_fallback` — on any exception/timeout, falls back to the mock and sets
  `fallback_used=True` with the error recorded. The application never pretends a real model answered.

## Metadata, cost & latency logging

Every classification call writes to `ai_logs`: purpose, provider, model, latency (ms), prompt and
completion tokens, **estimated** cost (from configurable per-1K rates), confidence, acceptance,
fallback flag and validation errors. Admins can inspect this on the Analytics page
(`GET /api/analytics/ai-logs`). Cost figures are estimates for tracking, not invoices.

## What the AI may never do

- Disable accounts, grant access, delete or modify data directly.
- Make employment-related or other consequential decisions.
- Execute SQL or call tools from ticket content.
- Bypass the approval checkpoints for sensitive workflows.