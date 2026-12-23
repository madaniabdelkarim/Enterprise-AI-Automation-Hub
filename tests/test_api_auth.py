"""Authentication API tests."""
from __future__ import annotations


def test_login_success(client, users):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "Admin#Test2026"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"]
    assert body["user"]["role"] == "admin"


def test_login_wrong_password(client, users):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"})
    assert resp.status_code == 401
    assert "Invalid credentials" in resp.json()["detail"]


def test_login_unknown_user_same_message(client, users):
    resp = client.post("/api/auth/login", json={"username": "ghost", "password": "whatever123"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid credentials"  # no username enumeration


def test_me_and_logout(client, admin_headers):
    assert client.get("/api/auth/me", headers=admin_headers).json()["username"] == "admin"
    assert client.post("/api/auth/logout", headers=admin_headers).status_code == 200
    assert client.get("/api/auth/me", headers=admin_headers).status_code == 401


def test_missing_and_invalid_token(client, users):
    assert client.get("/api/tickets").status_code == 401
    assert client.get("/api/tickets", headers={"Authorization": "Bearer bogus"}).status_code == 401
    assert client.get("/api/tickets", headers={"Authorization": "Basic abc"}).status_code == 401


def test_login_rate_limit(client, users):
    for _ in range(10):
        client.post("/api/auth/login", json={"username": "admin", "password": "bad-password"})
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "Admin#Test2026"})
    assert resp.status_code == 429


def test_validation_rejects_short_password(client):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "x"})
    assert resp.status_code == 422
