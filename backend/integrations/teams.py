"""Microsoft Teams notifications via incoming webhook (optional).

Mock mode records the message locally. Live mode POSTs an Adaptive Card to the
configured webhook URL. See docs/MICROSOFT_INTEGRATIONS.md for setup.
"""
from __future__ import annotations

from typing import Any

import httpx

from backend.config import Settings
from backend.integrations.base import IntegrationAdapter, base_status, write_mock_file


class TeamsAdapter(IntegrationAdapter):
    channel = "teams"
    display_name = "Microsoft Teams notifications"

    def __init__(self, settings: Settings) -> None:
        self.webhook_url = settings.teams_webhook_url

    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    def status(self) -> dict[str, Any]:
        return base_status(self, "Create an incoming webhook in a Teams channel and set EAH_TEAMS_WEBHOOK_URL.")

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        text = payload.get("text", "Notification from Enterprise AI Automation Hub")
        if not self.is_configured():
            path = write_mock_file(self.channel, {"text": text, "payload": payload})
            return {"ok": True, "mode": "mock", "detail": f"Recorded locally: {path.name}"}
        card = {
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard", "version": "1.4",
                    "body": [{"type": "TextBlock", "text": text, "wrap": True}],
                },
            }],
        }
        try:
            resp = httpx.post(self.webhook_url, json=card, timeout=15)
            resp.raise_for_status()
            return {"ok": True, "mode": "live", "detail": f"Teams webhook HTTP {resp.status_code}"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "mode": "live", "detail": f"Teams webhook failed: {exc}"[:300]}
