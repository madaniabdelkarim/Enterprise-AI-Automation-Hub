"""SharePoint ticket storage via Microsoft Graph (optional).

Mock mode appends to a local JSON file that mirrors a SharePoint list.
Live mode uses OAuth2 client credentials against Graph. The live path is
implemented but untested without an app registration and a SharePoint site.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from backend.config import PROJECT_ROOT, Settings
from backend.integrations.base import IntegrationAdapter, base_status

MOCK_LIST_PATH = PROJECT_ROOT / "data" / "integrations_outbox" / "sharepoint_mock_list.json"


class SharePointAdapter(IntegrationAdapter):
    channel = "sharepoint"
    display_name = "SharePoint ticket storage"

    def __init__(self, settings: Settings) -> None:
        self.tenant_id = settings.graph_tenant_id
        self.client_id = settings.graph_client_id
        self.client_secret = settings.graph_client_secret
        self.site_id = settings.sharepoint_site_id
        self.list_id = settings.sharepoint_list_id

    def is_configured(self) -> bool:
        return all([self.tenant_id, self.client_id, self.client_secret, self.site_id, self.list_id])

    def status(self) -> dict[str, Any]:
        return base_status(
            self,
            "Register an Entra ID app with Sites.ReadWrite.All, create a SharePoint list, "
            "set EAH_GRAPH_* / EAH_SHAREPOINT_* variables.",
        )

    def _access_token(self) -> str:
        resp = httpx.post(
            f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": "https://graph.microsoft.com/.default",
            },
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json()["access_token"]

    def send(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_configured():
            MOCK_LIST_PATH.parent.mkdir(parents=True, exist_ok=True)
            items = json.loads(MOCK_LIST_PATH.read_text(encoding="utf-8")) if MOCK_LIST_PATH.exists() else []
            items.append(payload)
            MOCK_LIST_PATH.write_text(json.dumps(items, indent=2, default=str), encoding="utf-8")
            return {"ok": True, "mode": "mock", "detail": f"Appended to local mock list ({len(items)} items)"}
        try:
            token = self._access_token()
            fields = {k: str(v)[:250] for k, v in payload.items()}
            resp = httpx.post(
                f"https://graph.microsoft.com/v1.0/sites/{self.site_id}/lists/{self.list_id}/items",
                json={"fields": fields},
                headers={"Authorization": f"Bearer {token}"},
                timeout=20,
            )
            resp.raise_for_status()
            return {"ok": True, "mode": "live", "detail": f"SharePoint item created, HTTP {resp.status_code}"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "mode": "live", "detail": f"SharePoint write failed: {exc}"[:300]}
