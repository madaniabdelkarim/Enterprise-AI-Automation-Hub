# 🏢 Enterprise AI Automation Hub

**Intelligent IT Operations & Workflow Automation Platform**

[![CI](https://github.com/madaniabdelkarim/Enterprise-AI-Automation-Hub/actions/workflows/ci.yml/badge.svg)](https://github.com/madaniabdelkarim/Enterprise-AI-Automation-Hub/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-112%20passing-brightgreen.svg)](tests/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

A working, full-stack automation platform for IT service management: tickets are created,
classified by a **hybrid rules + LLM engine**, routed through **deterministic workflows with human
approval checkpoints**, and analysed on a live dashboard — with optional Microsoft Power Platform
integrations and a data-grounded AI assistant.

> ⚠️ **Educational portfolio project.** All company data is **synthetic** (fictional company
> *Nexora Industries*). Microsoft integrations run in **mock mode** by default; live paths require
> real credentials and are clearly labelled. No compliance claims are made (see
> [Responsible AI](#-responsible-ai)). Runs on Windows, 8 GB RAM, no GPU, no paid services.

---

## 📋 Table of contents

- [Business problem](#-business-problem)
- [Screenshots](#-screenshots)
- [Architecture](#-architecture)
- [Features](#-features)
- [Installation](#-installation)
- [Configuration](#-configuration)
- [Example workflows](#-example-workflows)
- [API documentation](#-api-documentation)
- [Tests](#-tests)
- [Microsoft integrations](#-microsoft-integrations)
- [Responsible AI](#-responsible-ai)
- [Limitations](#-limitations)
- [Future development](#-future-development)
- [Project structure](#-project-structure)
- [Learning guide (French)](#-learning-guide-french)

---

## 🎯 Business problem

IT service desks spend a large share of their time on repetitive triage work: reading tickets,
guessing categories, assigning teams, chasing approvals and writing status updates. This project
automates that loop **without removing human control**:

1. An employee submits a ticket (VPN failure, password reset, suspicious email, access request…).
2. The platform validates the input and classifies it — deterministic rules first, an LLM only for
   ambiguous cases, with strict JSON validation and confidence thresholds.
3. A workflow engine executes the right process: assignment, notifications, resolution tracking —
   pausing at **human approval checkpoints** whenever confidence is low or the decision is sensitive
   (security containment, access grants).
4. Managers see live analytics; an AI assistant answers operational questions **from real database
   facts**, never from imagination.

The demonstration environment is the fictional company **Nexora Industries** with synthetic
employees, tickets and history.

## 📸 Screenshots

| Executive Overview | Ticket Management |
|---|---|
| ![Overview](assets/screenshots/overview.png) | ![Tickets](assets/screenshots/tickets.png) |

| Workflow Designer | Approvals Center |
|---|---|
| ![Designer](assets/screenshots/workflow_designer.png) | ![Approvals](assets/screenshots/approvals.png) |

| AI Assistant | Analytics |
|---|---|
| ![Assistant](assets/screenshots/assistant.png) | ![Analytics](assets/screenshots/analytics.png) |

## 🏗 Architecture

```
┌────────────────────────────┐        HTTP/JSON         ┌─────────────────────────────────┐
│  Streamlit frontend        │ ───────────────────────► │  FastAPI backend                │
│  (frontend/, app.py)       │   Bearer session token   │  (backend/)                     │
│  9 pages, Fluent 2 theme   │ ◄─────────────────────── │  RBAC on EVERY endpoint         │
└────────────────────────────┘                          │                                 │
                                                        │  ┌───────────────────────────┐  │
                                                        │  │ Workflow engine           │  │
                                                        │  │ states · retries ·        │  │
                                                        │  │ idempotency · approvals   │  │
                                                        │  └────────────┬──────────────┘  │
                                                        │               │                 │
                                                        │  ┌────────────▼──────────────┐  │
                                                        │  │ Classification service    │  │
                                                        │  │ rules → LLM → validation  │  │
                                                        │  │ → human review            │  │
                                                        │  └────────────┬──────────────┘  │
                                                        │               │                 │
                                                        │  ┌────────────▼──────────────┐  │
                                                        │  │ LLM provider abstraction  │  │
                                                        │  │ mock | OpenAI-compatible  │  │
                                                        │  │ fallback + cost/latency   │  │
                                                        │  └───────────────────────────┘  │
                                                        │                                 │
                                                        │  Repository layer (SQL isolated)│
                                                        │  SQLite ──► PostgreSQL later    │
                                                        │                                 │
                                                        │  Integration adapters           │
                                                        │  Teams · SharePoint · Power     │
                                                        │  Automate · Copilot · Power BI  │
                                                        │  (mock by default, live optional)│
                                                        └─────────────────────────────────┘
```

Design decisions:

- **FastAPI + Streamlit** are separate processes: all business logic is testable without the UI,
  and the frontend can later be replaced (Power Apps, React…) without touching the backend.
- **Repository pattern**: only `backend/repositories/` issues SQL. Swapping SQLite for PostgreSQL
  means reimplementing repositories, not business logic.
- **Deterministic workflow engine** in pure Python: explicit states, bounded retries, idempotency
  keys, persisted step history and approval checkpoints. No external queue or broker needed.
- **Provider-independent AI**: a `mock` provider keeps everything offline and free; any
  OpenAI-compatible endpoint (OpenAI, Azure OpenAI, Ollama, Groq…) can be plugged in via `.env`.

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) ·
[docs/WORKFLOW_ENGINE.md](docs/WORKFLOW_ENGINE.md) ·
[docs/AI_CLASSIFICATION.md](docs/AI_CLASSIFICATION.md)

## ✨ Features

| Area | What works |
|---|---|
| 🎫 Tickets | Create, edit, filter, search, assign, status transitions (validated), per-ticket audit history, closure |
| 🧠 Classification | Hybrid rules + LLM, strict JSON validation, confidence thresholds, injection detection, human-review routing, cost/latency logging |
| ⚙️ Workflows | 3 executable workflows, states, conditions, retries, idempotency, execution history, approval checkpoints, audit trail |
| ✅ Approvals | Pending queue, approve/reject with notes, role-restricted decisions, automatic workflow resume |
| 🤖 Assistant | 9 intents over approved backend queries, source references, facts/suggestions separation, AI disclosure, injection refusal, provider fallback |
| 📊 Analytics | 12+ metrics, filters, Plotly charts, CSV export (Power BI ready), explicit time-saved assumptions |
| 🔐 Security | Backend RBAC (admin/technician/requester), PBKDF2 password hashing, hashed session tokens, rate limiting, safe errors, audit log |
| 🔌 Integrations | Teams, SharePoint, Power Automate, Copilot Studio, Power BI adapters — mock mode always works, live mode optional and honestly labelled |
| 🖥 UX | Fluent 2-inspired light theme, 9 pages, empty states, responsive layout |

## 🚀 Installation

Requirements: **Python 3.11 or 3.12**, Windows / macOS / Linux, ~500 MB disk, no GPU.

### Windows PowerShell

```powershell
git clone https://github.com/madaniabdelkarim/Enterprise-AI-Automation-Hub.git
cd Enterprise-AI-Automation-Hub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env          # optional: defaults work offline
python scripts/seed_data.py          # synthetic demo data
```

### Run (two terminals)

```powershell
# Terminal 1 — backend API
.\.venv\Scripts\Activate.ps1
uvicorn backend.main:app --port 8000

# Terminal 2 — frontend
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

Open **http://localhost:8501**. Interactive API docs: **http://localhost:8000/docs**.

### Demo accounts (synthetic)

| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `Admin#Demo2026` |
| IT technician | `karim.tech` (or `lea.tech`) | `Tech#Demo2026` |
| Requester | `sophie.martin` | `User#Demo2026` |

These are demonstration credentials for synthetic accounts, not secrets. The backend enforces every
permission — the UI role display is cosmetic.

## ⚙️ Configuration

All settings use the `EAH_` prefix in `.env` (see [.env.example](.env.example)):

| Variable | Default | Purpose |
|---|---|---|
| `EAH_DATABASE_PATH` | `data/automation_hub.db` | SQLite file location |
| `EAH_LLM_PROVIDER` | `mock` | `mock` (offline) or `openai_compatible` |
| `EAH_LLM_BASE_URL` / `EAH_LLM_API_KEY` / `EAH_LLM_MODEL` | — | Any OpenAI-compatible endpoint (incl. Ollama `http://localhost:11434/v1`) |
| `EAH_RULE_CONFIDENCE_THRESHOLD` | `0.80` | Rules accepted above this heuristic score |
| `EAH_LLM_CONFIDENCE_THRESHOLD` | `0.70` | LLM results below this go to human review |
| `EAH_TEAMS_WEBHOOK_URL` | empty | Enables live Teams notifications |
| `EAH_POWER_AUTOMATE_WEBHOOK_URL` | empty | Enables live flow triggering |
| `EAH_GRAPH_*` / `EAH_SHAREPOINT_*` | empty | Enables live SharePoint storage |
| `EAH_POWERBI_PUSH_URL` | empty | Enables live Power BI push |

**Privacy note:** with a real external LLM configured, ticket text leaves your machine. Read
[docs/PRIVACY.md](docs/PRIVACY.md) first. The default `mock` provider sends nothing anywhere.

## 🔁 Example workflows

**A. Standard IT support** — `standard_support`
`validate → classify → priority → team suggestion → (human review if low confidence) → assign → notify → resolution tracking → analytics`

**B. Security incident** — `security_incident`
`validate → force critical/security triage → assign security → notify → 👤 security-lead approval → containment notes or escalation → analytics`

**C. Access request** — `access_request`
`validate → classify → 👤 manager approval → provisioning task for a human (never auto-provisioned) or rejection closure → requester notification → analytics`

Try it: create a ticket titled *"Access request: finance drive"* with a description mentioning
manager approval, then start `access_request` from Ticket Management. The execution pauses in the
**Approvals Center**; approve it as `admin` and watch the workflow resume in Execution History.

Full guide: [docs/WORKFLOW_ENGINE.md](docs/WORKFLOW_ENGINE.md).

## 📚 API documentation

Interactive Swagger UI at `/docs` when the backend runs. Reference:
[docs/API_REFERENCE.md](docs/API_REFERENCE.md). Highlights:

- `POST /api/auth/login` · `GET /api/auth/me`
- `POST/GET/PATCH /api/tickets` · `POST /api/tickets/{id}/status|assign|classify`
- `GET /api/workflows/definitions` · `POST /api/workflows/start` · `GET /api/workflows/executions`
- `GET /api/approvals` · `POST /api/approvals/{id}/decide`
- `POST /api/assistant/ask`
- `GET /api/analytics/metrics|export.csv|ai-logs|audit`
- `GET /api/integrations/status|outbox` · `POST /api/integrations/test`

## 🧪 Tests

```bash
python -m pytest tests/ -q     # 112 tests
python -m ruff check .         # lint
python scripts/probe_api.py    # end-to-end API smoke probe
```

Coverage: unit (rules, validation, injection, hashing, rate limiting), database/repositories,
workflow engine (retries, idempotency, approvals, conditions), API + permission matrix, assistant
grounding & injection refusal, analytics math, integration adapters (mock + simulated live
success/failure), frontend helpers. CI runs Ruff + pytest on Python 3.11 and 3.12
([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## 🔌 Microsoft integrations

The core runs **without any Microsoft licence**. Each adapter has a local mock mode and an optional
live mode that activates only with real credentials — the app never claims a connection succeeded
unless a real HTTP call returned success.

| Adapter | Mock mode | Live mode |
|---|---|---|
| Teams | outbox + local JSON | incoming webhook (Adaptive Card) |
| Power Automate | payload recorded locally | HTTP-trigger flow |
| SharePoint | local JSON list mirror | Microsoft Graph list items |
| Copilot Studio | labelled local response | published agent endpoint / custom connector pattern |
| Power BI | local export + CSV download | push dataset REST |

Guides: [docs/MICROSOFT_INTEGRATIONS.md](docs/MICROSOFT_INTEGRATIONS.md) ·
[docs/POWER_AUTOMATE_GUIDE.md](docs/POWER_AUTOMATE_GUIDE.md) (with a complete example flow).

## 🛡 Responsible AI

- **Human oversight by design**: low-confidence classifications, injection-flagged tickets,
  security containment and access grants always pause for a human decision.
- **No consequential automation**: the LLM never disables accounts, grants access, deletes data or
  makes employment decisions. Access provisioning is a *human task*, never an automatic action.
- **Transparency**: AI disclosure in the assistant, source references, facts vs suggestions
  separation, model metadata (provider, latency, tokens, estimated cost) logged for every call.
- **Confidence honesty**: scores are heuristic indicators, **not calibrated probabilities**.
- **Synthetic data only**; external LLM transmission is documented and opt-in.
- **No compliance claims**: this project does not claim GDPR or AI Act compliance. The use cases
  are analysed against the AI Act framework in [docs/AI_GOVERNANCE.md](docs/AI_GOVERNANCE.md).

Documents: [AI_GOVERNANCE](docs/AI_GOVERNANCE.md) · [PRIVACY](docs/PRIVACY.md) ·
[SECURITY](docs/SECURITY.md) · [LEGAL_REFERENCES](docs/LEGAL_REFERENCES.md) ·
[HUMAN_OVERSIGHT](docs/HUMAN_OVERSIGHT.md)

## ⚠️ Limitations

- SQLite + single-process engine: designed for demonstration, not high-concurrency production.
- Mock LLM is deterministic keyword logic, not a real language model; real-provider quality depends
  on the chosen endpoint. Live Microsoft paths are implemented but **untested without credentials**.
- Rate limiting is in-memory (resets on restart); sessions are not distributed.
- Time-saved figures are **estimates from explicit assumptions**, not measured improvements.
- Classification confidence is heuristic, not statistically calibrated.
- No SSO/MFA; demo authentication is intentionally simple (but hashed and backend-enforced).

## 🔭 Future development

- PostgreSQL repository implementation + Alembic migrations.
- Real Microsoft Graph/Teams live validation with a developer tenant.
- Power Apps canvas frontend over the same API; Copilot Studio custom connector from OpenAPI.
- Calibrated confidence (validation set + reliability diagrams), evaluation harness for the LLM path.
- Workflow editor UI persisting definitions to the database; scheduled triggers.
- OpenTelemetry tracing, structured JSON logs, SSO (Entra ID) integration.

## 📁 Project structure

```
Enterprise-AI-Automation-Hub/
├── app.py                    # Streamlit entry point
├── backend/
│   ├── main.py               # FastAPI app factory
│   ├── config.py             # EAH_* environment settings
│   ├── database.py           # SQLite schema + connections
│   ├── models.py             # Pydantic schemas, enums, transitions
│   ├── security.py           # hashing, sessions, RBAC, rate limiting
│   ├── repositories/         # the only SQL layer (tickets, users, workflows, audit)
│   ├── services/             # classification, assistant, analytics, notifications
│   ├── ai/                   # provider abstraction, prompts, validation, injection guard
│   ├── workflows/            # engine, step handlers, 3 definitions
│   ├── integrations/         # Teams, SharePoint, Power Automate, Copilot, Power BI
│   └── routers/              # API endpoints with permission checks
├── frontend/                 # api_client, theme, 9 pages
├── scripts/                  # seed_data.py, probe_api.py, capture_screenshots.py
├── tests/                    # 112 pytest tests
├── docs/                     # architecture, engines, governance, guides
├── LEARN_ENTERPRISE_AUTOMATION_FR.md   # beginner tutorial in French
└── .github/workflows/ci.yml
```

## 🇫🇷 Learning guide (French)

Un tutoriel complet pour débutants (problème métier, API, FastAPI, SQLite, classification, LLM,
workflows, approbations, intégrations Microsoft, analytics, sécurité, extensions, débogage, questions
d'entretien) : **[LEARN_ENTERPRISE_AUTOMATION_FR.md](LEARN_ENTERPRISE_AUTOMATION_FR.md)**.

## 📄 License

MIT — see [LICENSE](LICENSE). Built as a portfolio project by a Master's student; AI assistance was
used during development and is disclosed here. Synthetic data only; no real employee information.