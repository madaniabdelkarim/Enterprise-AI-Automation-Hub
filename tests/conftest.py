"""Shared fixtures: isolated temp database, app, users and auth headers per test."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.models import Role
from backend.repositories.tickets import TicketRepository
from backend.repositories.users import UserRepository


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(database_path=str(tmp_path / "test.db"), llm_provider="mock",
                    rule_confidence_threshold=0.80, llm_confidence_threshold=0.70)


@pytest.fixture()
def app(settings: Settings, tmp_path: Path):
    return create_app(settings=settings, db_path=tmp_path / "test.db")


@pytest.fixture()
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture()
def users(app) -> dict:
    repo = UserRepository(app.state.db)
    return {
        "admin": repo.create("admin", "Admin User", Role.admin, "service_desk", "Admin#Test2026"),
        "tech": repo.create("tech", "Tech User", Role.technician, "infrastructure", "Tech#Test2026"),
        "req": repo.create("req", "Requester User", Role.requester, "service_desk", "User#Test2026"),
    }


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def admin_headers(client, users) -> dict[str, str]:
    return _login(client, "admin", "Admin#Test2026")


@pytest.fixture()
def tech_headers(client, users) -> dict[str, str]:
    return _login(client, "tech", "Tech#Test2026")


@pytest.fixture()
def req_headers(client, users) -> dict[str, str]:
    return _login(client, "req", "User#Test2026")


@pytest.fixture()
def ticket(app, users):
    return TicketRepository(app.state.db).create(
        "VPN connection problem",
        "The VPN tunnel times out with error 442 since this morning while working remotely.",
        "req", category="vpn", priority="medium",
    )
