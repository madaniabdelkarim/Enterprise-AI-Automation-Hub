"""Database schema and repository tests."""
from __future__ import annotations

import pytest

from backend.database import connect, init_db
from backend.models import STATUS_TRANSITIONS, TicketStatus
from backend.repositories.audit import AILogRepository, AuditRepository
from backend.repositories.tickets import TicketRepository
from backend.repositories.workflows import WorkflowRepository


def test_schema_creates_all_tables(tmp_path):
    conn = connect(tmp_path / "x.db")
    init_db(conn)
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "sessions", "tickets", "ticket_events", "audit_log", "workflow_executions",
            "workflow_steps", "approvals", "ai_logs", "notifications_outbox"} <= tables
    conn.close()


def test_ticket_crud_and_events(app):
    repo = TicketRepository(app.state.db)
    t = repo.create("Printer broken", "The office printer shows error E-52 and will not print.", "EMP-0001")
    assert t.id.startswith("TCK-")
    assert t.status == "new"
    fetched = repo.get(t.id)
    assert fetched is not None and fetched.title == "Printer broken"
    repo.update_fields(t.id, "tester", {"priority": "high", "assigned_team": "endpoint_support"})
    assert repo.get(t.id).priority == "high"
    events = repo.events(t.id)
    assert any(e["action"] == "created" for e in events)
    assert any(e["action"] == "updated" for e in events)


def test_ticket_search_filters(app):
    repo = TicketRepository(app.state.db)
    repo.create("VPN down", "VPN tunnel fails for the whole remote team today.", "EMP-0001", category="vpn")
    repo.create("Phishing mail", "Suspicious email asking for credentials received by finance.", "EMP-0002",
                category="suspicious_email")
    assert len(repo.search(category="vpn")) == 1
    assert len(repo.search(query="phishing")) == 1
    assert len(repo.search(query="VPN")) == 1
    assert len(repo.search(requester_id="EMP-0002")) == 1
    assert repo.search(category="hardware") == []


def test_status_transitions_defined():
    assert TicketStatus.triaged in STATUS_TRANSITIONS[TicketStatus.new]
    assert TicketStatus.closed not in STATUS_TRANSITIONS[TicketStatus.new]
    assert STATUS_TRANSITIONS[TicketStatus.closed] == set()


def test_resolution_timestamp_set_once(app):
    repo = TicketRepository(app.state.db)
    t = repo.create("Reset password", "My password expired and I need a reset to sign in.", "EMP-0001")
    repo.set_status(t.id, "triaged", "tester")
    repo.set_status(t.id, "in_progress", "tester")
    repo.set_status(t.id, "resolved", "tester", "done")
    first = repo.get(t.id).resolved_at
    assert first is not None
    repo.set_status(t.id, "closed", "tester")
    assert repo.get(t.id).resolved_at == first


def test_workflow_repository_idempotency(app):
    repo = WorkflowRepository(app.state.db)
    e1 = repo.create_execution("standard_support", None, "tester", "key-1")
    e2 = repo.create_execution("standard_support", None, "tester", "key-1")
    assert e1["id"] == e2["id"]
    e3 = repo.create_execution("standard_support", None, "tester", "key-2")
    assert e3["id"] != e1["id"]


def test_audit_and_ai_logs(app):
    audit = AuditRepository(app.state.db)
    audit.log("tester", "ticket.created", "ticket", "TCK-1", {"a": 1})
    assert audit.recent()[0]["action"] == "ticket.created"
    ai = AILogRepository(app.state.db)
    ai.log(purpose="classification", provider="mock", model="m", latency_ms=5,
           prompt_tokens=10, completion_tokens=20, est_cost_usd=0.0, accepted=True)
    stats = ai.stats()
    assert stats["calls"] == 1 and stats["tokens"] == 30 and stats["accepted"] == 1


def test_unique_username(app):
    from backend.models import Role
    from backend.repositories.users import UserRepository

    repo = UserRepository(app.state.db)
    repo.create("dup", "A", Role.admin, "service_desk", "Password#123")
    with pytest.raises(ValueError):
        repo.create("dup", "B", Role.admin, "service_desk", "Password#123")
