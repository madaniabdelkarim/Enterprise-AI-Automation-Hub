"""Ticket API tests: validation, RBAC, filtering, transitions."""
from __future__ import annotations

PAYLOAD = {"title": "VPN not connecting", "description": "VPN tunnel times out with error 442 since this morning.",
           "requester_id": "req"}


def test_create_ticket(client, req_headers):
    resp = client.post("/api/tickets", headers=req_headers, json=PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"].startswith("TCK-")
    assert body["status"] == "new"


def test_create_validation(client, req_headers):
    bad = {"title": "x", "description": "short", "requester_id": "req"}
    assert client.post("/api/tickets", headers=req_headers, json=bad).status_code == 422
    bad2 = {**PAYLOAD, "requester_id": "invalid id!"}
    assert client.post("/api/tickets", headers=req_headers, json=bad2).status_code == 422


def test_requester_cannot_impersonate(client, req_headers):
    resp = client.post("/api/tickets", headers=req_headers, json={**PAYLOAD, "requester_id": "someone-else"})
    assert resp.status_code == 403


def test_requester_sees_only_own_tickets(client, req_headers, admin_headers):
    client.post("/api/tickets", headers=req_headers, json=PAYLOAD)
    client.post("/api/tickets", headers=admin_headers,
                json={"title": "Other person ticket", "description": "A ticket belonging to another synthetic employee.",
                      "requester_id": "EMP-0009"})
    mine = client.get("/api/tickets", headers=req_headers).json()
    assert mine and all(t["requester_id"] == "req" for t in mine)
    all_tickets = client.get("/api/tickets", headers=admin_headers).json()
    assert len(all_tickets) == 2


def test_requester_cannot_read_others_ticket(client, req_headers, admin_headers):
    other = client.post("/api/tickets", headers=admin_headers,
                        json={"title": "Private ticket", "description": "Belongs to another synthetic employee entirely.",
                              "requester_id": "EMP-0009"}).json()
    assert client.get(f"/api/tickets/{other['id']}", headers=req_headers).status_code == 403


def test_edit_and_assign_rbac(client, req_headers, tech_headers, ticket):
    assert client.patch(f"/api/tickets/{ticket.id}", headers=req_headers, json={"priority": "low"}).status_code == 403
    resp = client.patch(f"/api/tickets/{ticket.id}", headers=tech_headers, json={"priority": "high"})
    assert resp.status_code == 200 and resp.json()["priority"] == "high"
    assert client.post(f"/api/tickets/{ticket.id}/assign", headers=req_headers,
                       json={"team": "security"}).status_code == 403
    resp = client.post(f"/api/tickets/{ticket.id}/assign", headers=tech_headers, json={"team": "security"})
    assert resp.status_code == 200 and resp.json()["assigned_team"] == "security"
    assert client.post(f"/api/tickets/{ticket.id}/assign", headers=tech_headers,
                       json={"team": "unknown_team"}).status_code == 400


def test_status_transitions_enforced(client, tech_headers, ticket):
    resp = client.post(f"/api/tickets/{ticket.id}/status", headers=tech_headers,
                       json={"status": "closed", "note": "skip everything"})
    assert resp.status_code == 400  # new → closed is illegal
    assert client.post(f"/api/tickets/{ticket.id}/status", headers=tech_headers,
                       json={"status": "triaged"}).status_code == 200
    assert client.post(f"/api/tickets/{ticket.id}/status", headers=tech_headers,
                       json={"status": "in_progress"}).status_code == 200
    assert client.post(f"/api/tickets/{ticket.id}/status", headers=tech_headers,
                       json={"status": "resolved", "note": "fixed"}).status_code == 200
    assert client.post(f"/api/tickets/{ticket.id}/status", headers=tech_headers,
                       json={"status": "closed"}).status_code == 200
    assert client.post(f"/api/tickets/{ticket.id}/status", headers=tech_headers,
                       json={"status": "in_progress"}).status_code == 400  # closed is terminal


def test_filters_and_search(client, admin_headers, app):
    from backend.repositories.tickets import TicketRepository

    repo = TicketRepository(app.state.db)
    repo.create("Phishing email", "Suspicious email with a link asking for credentials.", "EMP-1", category="suspicious_email")
    repo.create("VPN issue", "VPN keeps dropping every few minutes today.", "EMP-2", category="vpn")
    assert len(client.get("/api/tickets", headers=admin_headers, params={"category": "vpn"}).json()) == 1
    assert len(client.get("/api/tickets", headers=admin_headers, params={"q": "phishing"}).json()) == 1


def test_events_endpoint(client, req_headers, ticket):
    resp = client.get(f"/api/tickets/{ticket.id}/events", headers=req_headers)
    assert resp.status_code == 200
    assert any(e["action"] == "created" for e in resp.json())


def test_classify_endpoint_rbac_and_result(client, req_headers, tech_headers, ticket):
    assert client.post(f"/api/tickets/{ticket.id}/classify", headers=req_headers).status_code == 403
    resp = client.post(f"/api/tickets/{ticket.id}/classify", headers=tech_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "vpn"
    assert 0 <= body["confidence"] <= 1
    assert body["suggested_team"] in ("service_desk", "infrastructure", "security", "endpoint_support", "access_management")


def test_404_for_unknown_ticket(client, admin_headers):
    assert client.get("/api/tickets/TCK-99999", headers=admin_headers).status_code == 404
