# Power Automate Integration Guide — a real example flow

This guide builds a flow that receives ticket events from the hub and posts a Teams notification,
then writes a row to a SharePoint list. It uses only standard connectors available in most
Microsoft 365 tenants (a Power Automate Premium licence may be required for the HTTP trigger in
some tenants — the hub's mock mode works regardless).

## Architecture

```
Hub workflow step "notify_team"
   │  POST JSON (EAH_POWER_AUTOMATE_WEBHOOK_URL)
   ▼
Power Automate: "When an HTTP request is received"
   ▼
Compose / Parse JSON  →  Post card in a Teams chat or channel
   ▼
(optional) SharePoint "Create item"  →  Response 200
```

## Step 1 — Create the flow

1. Go to https://make.powerautomate.com → **Create** → **Instant cloud flow** → skip trigger.
2. Add trigger: **When an HTTP request is received** (Request connector).
3. Paste this **JSON schema** (matches the hub's `ticket.assigned` payload):

```json
{
  "type": "object",
  "properties": {
    "event":      { "type": "string" },
    "ticket_id":  { "type": "string" },
    "title":      { "type": "string" },
    "priority":   { "type": "string" },
    "category":   { "type": "string" },
    "team":       { "type": "string" }
  }
}
```

4. Add **Post card in a chat or channel** (Microsoft Teams):
   - *Post as*: Flow bot; *Post in*: Channel; pick your team/channel.
   - Message body (dynamic content from the trigger):

```
🎫 New ticket assigned: @{triggerBody()?['ticket_id']}
Title: @{triggerBody()?['title']}
Priority: @{triggerBody()?['priority']} | Category: @{triggerBody()?['category']}
Team: @{triggerBody()?['team']}
```

5. (Optional) Add SharePoint **Create item** → site + `Tickets` list → map `Title` ←
   `ticket_id`, and other columns from the trigger body.
6. Add **Response** (Request connector): status `200`, body `{"received": true}`.
7. **Save**. The trigger now shows its **HTTP POST URL** — copy it.

## Step 2 — Configure the hub

```env
EAH_POWER_AUTOMATE_WEBHOOK_URL=https://prod-XX.westeurope.logic.azure.com:443/workflows/.../triggers/manual/paths/invoke?api-version=2016-06-01&sp=...&sig=...
```

Restart the backend. Settings & Integrations now shows `power_automate` in **live** mode.

## Step 3 — Test

- Settings page → *Send test message via power_automate*, or start a `standard_support` workflow
  on any ticket: the `notify_team` step posts a real event.
- Check the flow's **Run history** in Power Automate and the hub's **outbox**
  (`status=delivered`, `mode=live`).

## Security notes

- The trigger URL contains a shared-access signature: treat it as a **secret**, keep it in `.env`
  (never commit it). Rotate by regenerating the trigger URL.
- Restrict the flow's inputs with the schema above; don't accept arbitrary nested objects.
- For production, add authentication (e.g. validate a shared header) and consider Azure API
  Management in front of the trigger.

## Without any licence

Leave `EAH_POWER_AUTOMATE_WEBHOOK_URL` empty. The adapter stays in **mock** mode: payloads are
recorded locally and visible in the outbox, so you can demonstrate the exact integration contract
in interviews without a tenant.