"""Power Automate webhook trigger (optional).

Live mode POSTs the ticket event to a flow whose trigger is
"When an HTTP request is received". Mock mode records the payload locally.
A complete example flow is documented in docs/POWER_AUTOMATE_GUIDE.md.
"""
from __future__ import annotations

from typing import Any

import httpx

from backend.config import Settings
from backend.integrations.base import IntegrationAdapter, base_status, write_mock_file


class PowerAutomateAdapter(IntegrationAdapter):
    channel = "power_automate"
    display_name = "Power Automate flow trigger"

    def __init__(self, settings: Settings) -> None:
        self.webhook_url = settings.power_automate_webhook_url

    def is_configured(self) -> bool:
        return bool(self.webhook_url)

    def status(self) -> dict[str, Any]:
        return base_status(self, "Create a flow with an HTTP request trigger and set EAH_POWER_AUTOMATE_WEBHOOK_URL.")

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured():
            path = write_mock_file(self.channel, payload)
            return {"ok": True, "mode": "mock", "detail": f"Flow payload recorded locally: {path.name}"}
        try:
            resp = httpx.post(self.webhook_url, json=payload, timeout=20)
            resp.raise_for_status()
            return {"ok": True, "mode": "live", "detail": f"Flow triggered, HTTP {resp.status_code}"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "mode": "live", "detail": f"Flow trigger failed: {exc}"[:300]}
