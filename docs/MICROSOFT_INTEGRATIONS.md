# Microsoft Ecosystem Integrations

The platform is designed to be relevant to Microsoft automation roles (Power Automate, Power Apps,
Copilot Studio, Power BI) **without requiring any paid licence to run**. Every adapter has:

- **Mock mode (default)** — fully local, always available, writes to the notification outbox and
  `data/integrations_outbox/`. Perfect for demos and tests.
- **Live mode (optional)** — real HTTP implementations that activate only when credentials are
  configured. These paths are implemented but **untested without real credentials/licences**; the
  app never claims success unless a real HTTP call returned success.

Official references studied for this design:

- Power Automate: https://learn.microsoft.com/en-us/power-automate/
- Copilot Studio: https://learn.microsoft.com/en-us/microsoft-copilot-studio/
- Power Apps: https://learn.microsoft.com/en-us/power-apps/
- Power BI: https://learn.microsoft.com/en-us/power-bi/

## 1. Microsoft Teams notifications (`teams`)

**Mock:** message recorded in the outbox + a local JSON file.
**Live:** POST an Adaptive Card to a channel incoming webhook.

Setup:
1. In Teams, open a channel → *Workflows* (or *Connectors*) → **Incoming Webhook** → create.
2. Copy the webhook URL into `.env`: `EAH_TEAMS_WEBHOOK_URL=https://...`
3. Restart the backend; Settings page shows mode `live`; use *Send test message*.

Note: Microsoft is migrating Office 365 connectors to Power Automate workflows; if your tenant
disables legacy connectors, create a flow with an HTTP trigger that posts to Teams instead and use
the Power Automate adapter below.

## 2. Power Automate webhook (`power_automate`)

**Mock:** the event payload is recorded locally.
**Live:** POST the event JSON to a flow triggered by *When an HTTP request is received*.

Events emitted: `ticket.assigned`, `security.incident`, `ticket.requester_update`.
Complete example flow (with schema and steps): [POWER_AUTOMATE_GUIDE.md](POWER_AUTOMATE_GUIDE.md).

## 3. SharePoint ticket storage (`sharepoint`)

**Mock:** appends to `data/integrations_outbox/sharepoint_mock_list.json` (mirrors a list).
**Live:** Microsoft Graph client-credentials flow → `POST /sites/{site}/lists/{list}/items`.

Setup:
1. Create a SharePoint list (e.g. `Tickets`) with columns matching ticket fields.
2. Register an app in Entra ID (app registration) with **application** permission
   `Sites.ReadWrite.All` (admin consent), create a client secret.
3. Set `EAH_GRAPH_TENANT_ID`, `EAH_GRAPH_CLIENT_ID`, `EAH_GRAPH_CLIENT_SECRET`,
   `EAH_SHAREPOINT_SITE_ID`, `EAH_SHAREPOINT_LIST_ID`.

Least-privilege note: prefer `Sites.Selected` scoped to the specific site in production.

## 4. Copilot Studio agent connection (`copilot_studio`)

Two directions:

- **Inbound (recommended):** import the hub's OpenAPI schema (`http://localhost:8000/openapi.json`)
  as a **custom connector** in Power Platform, then let a Copilot Studio agent call approved
  endpoints (e.g. `/api/assistant/ask`) with a service account token. The agent gets data-grounded
  answers with the same RBAC and injection guards.
- **Outbound:** set `EAH_COPILOT_AGENT_URL` to a published agent HTTP endpoint; the adapter
  forwards questions. Mock mode returns a clearly-labelled local response.

## 5. Power BI analytics export (`power_bi`)

**Always available, no licence:** Analytics page → *Download tickets CSV* → import into Power BI
Desktop (free) or any BI tool. `GET /api/analytics/export.csv` returns the same data.
**Optional live:** create a **push dataset** in a Power BI workspace and set `EAH_POWERBI_PUSH_URL`;
the adapter POSTs row arrays to the dataset REST endpoint.

## Honesty policy

- `GET /api/integrations/status` reports `mode`, `configured`, and setup hints for every adapter.
- Every send is recorded in `notifications_outbox` with `mode` and `status`
  (`delivered`/`failed`/`recorded`) — inspect it on the Settings page.
- Failures are surfaced verbatim (truncated), never hidden or converted into fake successes.