"""Workflow + approval API tests."""
from __future__ import annotations


def test_definitions_listed(client, req_headers):
    resp = client.get("/api/workflows/definitions", headers=req_headers)
    assert resp.status_code == 200
    keys = {d["key"] for d in resp.json()}
    assert keys == {"standard_support", "security_incident", "access_request"}
    for d in resp.json():
        assert d["steps"] and all("name" in s for s in d["steps"])


def test_start_workflow_rbac(client, req_headers, tech_headers, ticket):
    payload = {"workflow_key": "standard_support", "ticket_id": ticket.id}
    assert client.post("/api/workflows/start", headers=req_headers, json=payload).status_code == 403
    resp = client.post("/api/workflows/start", headers=tech_headers, json=payload)
    assert resp.status_code == 200
    assert resp.json()["status"] in ("completed", "awaiting_approval")


def test_start_unknown_workflow(client, tech_headers, ticket):
    resp = client.post("/api/workflows/start", headers=tech_headers,
                       json={"workflow_key": "nope", "ticket_id": ticket.id})
    assert resp.status_code == 400


def test_execution_history_and_steps(client, tech_headers, ticket):
    execution = client.post("/api/workflows/start", headers=tech_headers,
                            json={"workflow_key": "standard_support", "ticket_id": ticket.id}).json()
    listing = client.get("/api/workflows/executions", headers=tech_headers).json()
    assert any(e["id"] == execution["id"] for e in listing)
    detail = client.get(f"/api/workflows/executions/{execution['id']}", headers=tech_headers).json()
    assert detail["steps"]
    assert detail["idempotency_key"] == f"standard_support:{ticket.id}"


def test_requester_execution_scoping(client, req_headers, tech_headers, app):
    from backend.repositories.tickets import TicketRepository

    other = TicketRepository(app.state.db).create(
        "Other ticket", "A ticket that belongs to a different synthetic employee.", "EMP-0009")
    execution = client.post("/api/workflows/start", headers=tech_headers,
                            json={"workflow_key": "standard_support", "ticket_id": other.id}).json()
    assert client.get(f"/api/workflows/executions/{execution['id']}", headers=req_headers).status_code == 403
    listed = client.get("/api/workflows/executions", headers=req_headers).json()
    assert all(e["id"] != execution["id"] for e in listed)


def test_approval_flow_via_api(client, admin_headers, tech_headers, app):
    from backend.repositories.tickets import TicketRepository

    ticket = TicketRepository(app.state.db).create(
        "Access request", "I need access to the finance shared drive for the quarterly audit.", "EMP-0001")
    execution = client.post("/api/workflows/start", headers=admin_headers,
                            json={"workflow_key": "access_request", "ticket_id": ticket.id}).json()
    assert execution["status"] == "awaiting_approval"
    approvals = client.get("/api/approvals", headers=admin_headers, params={"status_filter": "pending"}).json()
    approval = next(a for a in approvals if a["execution_id"] == execution["id"])
    # Technician cannot decide a manager checkpoint.
    assert client.post(f"/api/approvals/{approval['id']}/decide", headers=tech_headers,
                       json={"decision": "approve"}).status_code == 403
    resp = client.post(f"/api/approvals/{approval['id']}/decide", headers=admin_headers,
                       json={"decision": "approve", "note": "entitlements verified"})
    assert resp.status_code == 200
    assert resp.json()["execution"]["status"] == "completed"
    # Double decision rejected.
    assert client.post(f"/api/approvals/{approval['id']}/decide", headers=admin_headers,
                       json={"decision": "approve"}).status_code == 400


def test_technician_can_approve_triage_review(client, tech_headers, app):
    from backend.repositories.tickets import TicketRepository

    ticket = TicketRepository(app.state.db).create(
        "Something vague", "It was a bit odd yesterday, not sure what happened exactly.", "EMP-0001")
    execution = client.post("/api/workflows/start", headers=tech_headers,
                            json={"workflow_key": "standard_support", "ticket_id": ticket.id}).json()
    assert execution["status"] == "awaiting_approval"
    approvals = client.get("/api/approvals", headers=tech_headers, params={"status_filter": "pending"}).json()
    assert len(approvals) == 1 and approvals[0]["step_name"] == "human_triage_review"
    resp = client.post(f"/api/approvals/{approvals[0]['id']}/decide", headers=tech_headers,
                       json={"decision": "approve", "note": "triage confirmed"})
    assert resp.status_code == 200
    assert resp.json()["execution"]["status"] == "completed"


def test_resume_endpoint(client, tech_headers, ticket):
    execution = client.post("/api/workflows/start", headers=tech_headers,
                            json={"workflow_key": "standard_support", "ticket_id": ticket.id}).json()
    resp = client.post(f"/api/workflows/executions/{execution['id']}/resume", headers=tech_headers)
    assert resp.status_code == 200  # completed → idempotent no-op
    assert resp.json()["status"] == "completed"
