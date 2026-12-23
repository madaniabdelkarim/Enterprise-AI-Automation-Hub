"""Integration adapter tests: mock mode, outbox, honest live-mode behaviour."""
from __future__ import annotations

import json

import httpx

from backend.config import Settings
from backend.integrations.copilot_studio import CopilotStudioAdapter
from backend.integrations.power_bi import PowerBIAdapter
from backend.integrations.sharepoint import SharePointAdapter
from backend.integrations.teams import TeamsAdapter
from backend.services.notifications import NotificationService, build_adapters


def test_all_adapters_default_to_mock():
    adapters = build_adapters(Settings())
    assert len(adapters) == 5
    for adapter in adapters.values():
        assert not adapter.is_configured()
        assert adapter.status()["mode"] == "mock"
        assert adapter.status()["setup_hint"]


def test_teams_mock_send(app, settings):
    service = NotificationService(app.state.db, settings)
    result = service.notify("teams", {"text": "hello teams"})
    assert result["ok"] and result["mode"] == "mock"
    outbox = service.outbox()
    assert outbox[0]["channel"] == "teams" and outbox[0]["status"] == "delivered"


def test_power_automate_mock_payload(app, settings):
    service = NotificationService(app.state.db, settings)
    result = service.notify("power_automate", {"event": "ticket.created", "ticket_id": "TCK-1"})
    assert result["ok"] and result["mode"] == "mock"


def test_sharepoint_mock_list_appends(settings, tmp_path, monkeypatch):
    import backend.integrations.sharepoint as sp

    mock_path = tmp_path / "sp_list.json"
    monkeypatch.setattr(sp, "MOCK_LIST_PATH", mock_path)
    adapter = SharePointAdapter(settings)
    assert adapter.send({"Title": "T1"})["ok"]
    assert adapter.send({"Title": "T2"})["ok"]
    items = json.loads(mock_path.read_text(encoding="utf-8"))
    assert [i["Title"] for i in items] == ["T1", "T2"]


def test_power_bi_mock_export(settings):
    result = PowerBIAdapter(settings).send({"rows": [{"id": "TCK-1", "category": "vpn"}]})
    assert result["ok"] and result["mode"] == "mock"


def test_copilot_mock_is_labelled(settings):
    result = CopilotStudioAdapter(settings).send({"text": "hello agent"})
    assert result["ok"] and result["mode"] == "mock"
    assert "mock" in result["detail"].lower()


def test_teams_live_success_monkeypatched(monkeypatch):
    settings = Settings(teams_webhook_url="https://example.webhook.office.com/webhookb2/test")
    adapter = TeamsAdapter(settings)
    assert adapter.is_configured() and adapter.status()["mode"] == "live"

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

    captured = {}

    def fake_post(url, json=None, timeout=None):
        captured["url"] = url
        captured["card"] = json
        return FakeResponse()

    monkeypatch.setattr(httpx, "post", fake_post)
    result = adapter.send({"text": "live test"})
    assert result["ok"] and result["mode"] == "live"
    assert captured["url"] == settings.teams_webhook_url
    assert captured["card"]["attachments"][0]["contentType"].endswith("adaptive")


def test_teams_live_failure_is_reported_not_faked(monkeypatch):
    settings = Settings(teams_webhook_url="https://example.webhook.office.com/webhookb2/test")

    def fake_post(url, json=None, timeout=None):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "post", fake_post)
    result = TeamsAdapter(settings).send({"text": "live test"})
    assert not result["ok"] and result["mode"] == "live"
    assert "failed" in result["detail"].lower()


def test_failed_notification_recorded_as_failed(app, settings, monkeypatch):
    service = NotificationService(app.state.db, settings)

    def boom(payload):
        return {"ok": False, "mode": "mock", "detail": "simulated failure"}

    monkeypatch.setattr(service.adapters["teams"], "send", boom)
    service.notify("teams", {"text": "x"})
    assert service.outbox()[0]["status"] == "failed"


def test_unknown_channel(app, settings):
    service = NotificationService(app.state.db, settings)
    result = service.notify("slack", {"text": "x"})
    assert not result["ok"]


def test_integration_endpoints(client, admin_headers, tech_headers):
    statuses = client.get("/api/integrations/status", headers=admin_headers).json()
    assert all(s["mode"] == "mock" for s in statuses)
    resp = client.post("/api/integrations/test", headers=admin_headers, json={"channel": "teams"})
    assert resp.json()["ok"] and resp.json()["mode"] == "mock"
    assert client.post("/api/integrations/test", headers=tech_headers,
                       json={"channel": "teams"}).status_code == 403
    assert client.post("/api/integrations/test", headers=admin_headers,
                       json={"channel": "unknown"}).status_code == 400
    assert client.get("/api/integrations/outbox", headers=tech_headers).status_code == 200
