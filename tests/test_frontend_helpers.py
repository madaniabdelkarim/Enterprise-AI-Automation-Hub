"""Frontend helper smoke tests (no Streamlit runtime required)."""
from __future__ import annotations

import httpx

from frontend.api_client import APIClient
from frontend.theme import PRIORITY_COLORS, STATUS_COLORS, badge, priority_badge, status_badge


def test_badges_render_html():
    assert "CRITICAL" in priority_badge("critical")
    assert PRIORITY_COLORS["critical"] in priority_badge("critical")
    assert "IN PROGRESS" in status_badge("in_progress")
    assert STATUS_COLORS["resolved"] in status_badge("resolved")
    assert badge("X", "#000000").startswith("<span")


def test_api_client_success(monkeypatch):
    class FakeResponse:
        status_code = 200
        headers = {"content-type": "application/json"}
        content = b'{"ok": true}'

        def json(self):
            return {"ok": True}

    monkeypatch.setattr(httpx, "request", lambda *a, **k: FakeResponse())
    ok, data = APIClient("http://x", "token").get("/api/health")
    assert ok and data == {"ok": True}


def test_api_client_error_surface(monkeypatch):
    class FakeResponse:
        status_code = 403
        headers = {"content-type": "application/json"}
        content = b'{"detail": "forbidden"}'
        text = '{"detail": "forbidden"}'

        def json(self):
            return {"detail": "forbidden"}

    monkeypatch.setattr(httpx, "request", lambda *a, **k: FakeResponse())
    ok, data = APIClient("http://x", "token").get("/api/tickets")
    assert not ok and data == "forbidden"


def test_api_client_connection_error(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "request", boom)
    ok, data = APIClient("http://x").get("/api/health")
    assert not ok and "Cannot reach the backend" in data
