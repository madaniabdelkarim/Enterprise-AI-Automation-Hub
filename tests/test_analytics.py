"""Analytics computation and endpoint tests."""
from __future__ import annotations

from datetime import timedelta

from backend.security import utcnow
from backend.services.analytics import TIME_SAVED_ASSUMPTIONS, compute_metrics


def _seed(app):
    from backend.repositories.tickets import TicketRepository

    repo = TicketRepository(app.state.db)
    now = utcnow()
    # 2 resolved VPN tickets (25 min assumption each), 1 open phishing ticket.
    for i in range(2):
        t = repo.create(f"VPN issue {i}", "VPN tunnel timeout for remote users this morning.", "EMP-1",
                        category="vpn", created_at=now - timedelta(days=5))
        repo.set_status(t.id, "triaged", "seed")
        repo.set_status(t.id, "in_progress", "seed")
        repo.set_status(t.id, "resolved", "seed", "fixed")
        resolved_at = (now - timedelta(days=5) + timedelta(hours=10)).isoformat()
        app.state.db.execute("UPDATE tickets SET resolved_at = ? WHERE id = ?", (resolved_at, t.id))
    repo.create("Phishing", "Suspicious email asking for credentials via a link.", "EMP-2", category="suspicious_email")
    app.state.db.commit()


def test_metrics_counts_and_resolution_time(app):
    _seed(app)
    m = compute_metrics(app.state.db)
    assert m["total_tickets"] == 3
    assert m["open_tickets"] == 1
    assert m["resolved_tickets"] == 2
    assert m["tickets_by_category"]["vpn"] == 2
    assert m["avg_resolution_hours"] == 10.0
    assert len(m["volume_over_time"]) >= 1


def test_time_saved_uses_explicit_assumptions(app):
    _seed(app)
    m = compute_metrics(app.state.db)
    expected_minutes = 2 * TIME_SAVED_ASSUMPTIONS["minutes_per_category"]["vpn"]
    assert m["estimated_time_saved_hours"] == round(expected_minutes / 60.0, 1)
    assert "ESTIMATE" in m["time_saved_assumptions"]["label"]


def test_metrics_filters(app):
    _seed(app)
    m = compute_metrics(app.state.db, category="vpn")
    assert m["total_tickets"] == 2
    m = compute_metrics(app.state.db, priority="medium", team="nobody")
    assert m["total_tickets"] == 0


def test_empty_database_metrics(app):
    m = compute_metrics(app.state.db)
    assert m["total_tickets"] == 0
    assert m["avg_resolution_hours"] is None
    assert m["workflow_success_rate"] is None


def test_metrics_endpoint_and_export_rbac(client, admin_headers, req_headers, app):
    _seed(app)
    resp = client.get("/api/analytics/metrics", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["total_tickets"] == 3
    assert client.get("/api/analytics/export.csv", headers=admin_headers).status_code == 200
    assert client.get("/api/analytics/export.csv", headers=req_headers).status_code == 403
    assert client.get("/api/analytics/audit", headers=admin_headers).status_code == 200
    assert client.get("/api/analytics/ai-logs", headers=req_headers).status_code == 403


def test_workflow_metrics_after_real_run(client, admin_headers, ticket, app):
    client.post("/api/workflows/start", headers=admin_headers,
                json={"workflow_key": "standard_support", "ticket_id": ticket.id})
    m = compute_metrics(app.state.db)
    assert m["workflow_executions"] == 1
    assert m["workflow_success_rate"] == 1.0
    assert m["workflow_failure_rate"] == 0.0
