"""Copilot Studio agent connection (optional, documented pattern).

The platform exposes a clean REST API that a Copilot Studio agent can call as
a custom connector (see docs/MICROSOFT_INTEGRATIONS.md). This adapter provides
the outbound direction: forwarding a question to a published agent endpoint.
Mock mode returns a clearly-labelled local response.
"""
from __future__ import annotations

from typing import Any

import httpx

from backend.config import Settings
from backend.integrations.base import IntegrationAdapter, base_status


class CopilotStudioAdapter(IntegrationAdapter):
    channel = "copilot_studio"
    display_name = "Copilot Studio agent connection"

    def __init__(self, settings: Settings) -> None:
        self.agent_url = settings.copilot_agent_url

    def is_configured(self) -> bool:
        return bool(self.agent_url)

    def status(self) -> dict[str, Any]:
        return base_status(
            self,
            "Publish a Copilot Studio agent with an HTTP endpoint, or import the hub's OpenAPI "
            "schema as a custom connector. Set EAH_COPILOT_AGENT_URL for outbound calls.",
        )

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        question = payload.get("text", "")
        if not self.is_configured():
            return {
                "ok": True, "mode": "mock",
                "detail": "Mock agent response: use the hub's AI Assistant page for data-grounded answers. "
                          "Configure EAH_COPILOT_AGENT_URL to reach a real published agent.",
                "question": question,
            }
        try:
            resp = httpx.post(self.agent_url, json={"question": question}, timeout=30)
            resp.raise_for_status()
            return {"ok": True, "mode": "live", "detail": f"Agent responded, HTTP {resp.status_code}",
                    "response": resp.text[:2000]}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "mode": "live", "detail": f"Agent call failed: {exc}"[:300]}
