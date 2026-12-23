"""Power BI analytics export (optional push dataset; CSV export always works).

The analytics router always offers CSV/JSON export that Power BI can import
directly — no licence required. If a Power BI push-dataset REST URL is
configured, rows can also be pushed live (implemented, untested without a
workspace and dataset).
"""
from __future__ import annotations

from typing import Any

import httpx

from backend.config import Settings
from backend.integrations.base import IntegrationAdapter, base_status, write_mock_file


class PowerBIAdapter(IntegrationAdapter):
    channel = "power_bi"
    display_name = "Power BI analytics export"

    def __init__(self, settings: Settings) -> None:
        self.push_url = settings.powerbi_push_url

    def is_configured(self) -> bool:
        return bool(self.push_url)

    def status(self) -> dict[str, Any]:
        return base_status(
            self,
            "Create a streaming/push dataset in Power BI and set EAH_POWERBI_PUSH_URL. "
            "CSV export from the Analytics page works without any licence.",
        )

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        rows = payload.get("rows", [])
        if not self.is_configured():
            path = write_mock_file(self.channel, {"rows": rows})
            return {"ok": True, "mode": "mock", "detail": f"Export recorded locally: {path.name} ({len(rows)} rows)"}
        try:
            resp = httpx.post(self.push_url, json=rows, timeout=20)
            resp.raise_for_status()
            return {"ok": True, "mode": "live", "detail": f"Pushed {len(rows)} rows, HTTP {resp.status_code}"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "mode": "live", "detail": f"Power BI push failed: {exc}"[:300]}
