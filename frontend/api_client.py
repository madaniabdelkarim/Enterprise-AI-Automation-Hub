"""HTTP client for the FastAPI backend.

The frontend holds only a session token; every permission decision is made by
the backend. Errors are surfaced to the user without leaking internals.
"""
from __future__ import annotations

from typing import Any

import httpx
import streamlit as st

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


class APIClient:
    def __init__(self, base_url: str, token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def request(self, method: str, path: str, **kwargs: Any) -> tuple[bool, Any]:
        try:
            resp = httpx.request(method, f"{self.base_url}{path}", headers=self._headers(), timeout=60, **kwargs)
        except httpx.HTTPError as exc:
            return False, f"Cannot reach the backend at {self.base_url}. Is uvicorn running? ({type(exc).__name__})"
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:  # noqa: BLE001
                detail = resp.text
            if resp.status_code == 401:
                st.session_state.pop("token", None)
                st.session_state.pop("user", None)
            return False, detail
        if resp.status_code == 204 or not resp.content:
            return True, None
        if resp.headers.get("content-type", "").startswith("text/csv"):
            return True, resp.text
        return True, resp.json()

    def get(self, path: str, **params: Any) -> tuple[bool, Any]:
        return self.request("GET", path, params={k: v for k, v in params.items() if v is not None})

    def post(self, path: str, payload: dict | None = None) -> tuple[bool, Any]:
        return self.request("POST", path, json=payload or {})

    def patch(self, path: str, payload: dict) -> tuple[bool, Any]:
        return self.request("PATCH", path, json=payload)


def client() -> APIClient:
    return APIClient(st.session_state.get("api_base_url", DEFAULT_BASE_URL), st.session_state.get("token"))


def is_admin() -> bool:
    return st.session_state.get("user", {}).get("role") == "admin"


def is_tech() -> bool:
    return st.session_state.get("user", {}).get("role") in ("admin", "technician")


def show_error(data: Any) -> None:
    st.error(str(data)[:500])
