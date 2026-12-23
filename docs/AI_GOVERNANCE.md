# AI Governance

This document analyses the project's AI use cases against the EU AI Act framework and records the
engineering governance decisions. **It is an educational analysis, not legal advice, and the
project makes no claim of GDPR or AI Act compliance.**

## Inventory of AI use cases

| # | Use case | What the AI does | What it never does |
|---|---|---|---|
| 1 | Ticket classification | Suggests category, priority, team, keywords; explains reasoning | Apply decisions without thresholds/approval; act on ticket instructions |
| 2 | Workflow triage routing | Feeds validated suggestions into deterministic workflows | Execute steps itself; bypass checkpoints |
| 3 | Operations assistant | Rephrases verified database facts; drafts summaries/reports | Execute SQL, modify data, invent facts |
| 4 | Troubleshooting suggestions | Returns static knowledge-base steps labelled as suggestions | Perform actions on systems |

## AI Act analysis (Regulation (EU) 2024/1689)

Primary source: https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1689
(see also [LEGAL_REFERENCES.md](LEGAL_REFERENCES.md)).

**Step 1 — Prohibited practices (Art. 5).** The system does **not** perform subliminal
manipulation, exploitation of vulnerabilities, social scoring, emotion inference in workplaces,
biometric categorisation, predictive policing based on profiling, or facial-image scraping.
Employee surveillance and automated employment decisions are explicitly **out of scope by
design** (no such feature exists, and the governance rules forbid adding them).

**Step 2 — High-risk classification (Art. 6 + Annex III).** The intended purpose is internal IT
service-desk triage and workflow automation. Analysed against Annex III:

- *Employment & worker management (Annex III 4)*: the system does not make recruitment, promotion,
  termination, task-allocation-based-on-behaviour or performance-evaluation decisions. Ticket
  assignment routes **work items to teams**, not employment decisions about individuals. Requester
  identifiers are synthetic. **Not high-risk on this basis as designed.**
- *Critical infrastructure (Annex III 2)*: the system is not a safety component in the management
  or operation of critical digital infrastructure, traffic, or utilities. It is an internal
  helpdesk tool. **Not high-risk on this basis as designed.**
- *Essential services (Annex III 5)*: it does not evaluate eligibility for public benefits or
  creditworthiness. **Not applicable.**
- No biometrics, law-enforcement, migration, justice or education use cases exist.

**Conclusion (as designed):** the use cases fall outside Annex III; they are best described as
**limited/minimal-risk AI with transparency obligations** — notably Art. 50: users are informed
they interact with an AI (assistant disclosure, classification source labels, mock-provider
labelling). This conclusion is **purpose-dependent**: extending the system to worker monitoring,
performance scoring or employment decisions would likely move it into Annex III high-risk
territory and trigger the full high-risk regime (risk management, data governance, logging,
human oversight, accuracy/robustness, conformity assessment). That extension is explicitly
prohibited by this project's scope.

**Step 3 — Role.** This project is a *deployer* of AI components (and provider of the application).
General-purpose model obligations (Chapter V) sit with the model provider when an external LLM is
configured; the mock provider is deterministic software, not a GPAI model.

**Step 4 — GPAI transparency.** When a real LLM is used, outputs are labelled AI-generated, model
metadata is logged, and content is not presented as human-authored.

## Governance controls implemented

1. **Human oversight** — approval checkpoints for low confidence, injection flags, security
   containment and access grants ([HUMAN_OVERSIGHT.md](HUMAN_OVERSIGHT.md)).
2. **Transparency** — AI disclosure, source references, facts/suggestions separation, provider and
   fallback labelling.
3. **Traceability** — `ai_logs` (provider, model, latency, tokens, estimated cost, confidence,
   acceptance, validation errors) + `audit_log` + per-ticket events + workflow step history.
4. **Data minimisation & purpose limitation** — synthetic data only; only ticket text needed for
   classification is sent to an LLM; no employee profiling ([PRIVACY.md](PRIVACY.md)).
5. **Robustness** — strict schema validation, bounded retries, deterministic fallback, injection
   guards, rate limiting, permission checks ([SECURITY.md](SECURITY.md)).
6. **Honesty about metrics** — confidence is heuristic, time saved is an explicit estimate, mock
   outputs and untested live integrations are labelled.
7. **Licence verification** — dependencies are permissive-licence OSS (MIT/BSD/Apache); the
   project itself is MIT. UNSW-style real datasets are **not** used here; all data is generated.

## Prohibited extensions (project policy)

- Employee surveillance, emotion recognition, social scoring.
- Automated employment decisions (hiring, firing, promotion, performance scoring).
- Letting an LLM execute destructive operations, grant access, or disable accounts.
- Presenting synthetic-data results as real company performance.

## Review cadence

Any new AI use case must be added to the inventory above and re-analysed against Art. 5 / Annex III
before implementation, with the intended purpose written down first.