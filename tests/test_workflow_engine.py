"""Workflow engine tests: states, retries, idempotency, approvals, audit."""
from __future__ import annotations

import json

import pytest

from backend.workflows.engine import StepSpec, WorkflowDefinition, WorkflowEngine


@pytest.fixture()
def engine(app, settings):
    return WorkflowEngine(app.state.db, settings, sleep=lambda s: None)


def test_standard_workflow_completes(engine, ticket):
    execution = engine.start("standard_support", ticket.id, "admin")
    assert execution["status"] == "completed"
    steps = engine.workflows.steps(execution["id"])
    names = [s["step_name"] for s in steps if s["status"] == "completed"]
    assert "validate_input" in names and "classify" in names and "notify_team" in names
    refreshed = engine.tickets.get(ticket.id)
    assert refreshed.status == "in_progress"
    assert refreshed.assigned_team == "infrastructure"


def test_idempotency_duplicate_start(engine, ticket):
    e1 = engine.start("standard_support", ticket.id, "admin")
    e2 = engine.start("standard_support", ticket.id, "admin")
    assert e1["id"] == e2["id"]
    # No duplicated notifications: notify step recorded exactly once.
    steps = engine.workflows.steps(e1["id"])
    assert sum(1 for s in steps if s["step_name"] == "notify_team" and s["status"] == "completed") == 1


def test_explicit_idempotency_key(engine, ticket):
    e1 = engine.start("standard_support", ticket.id, "admin", idempotency_key="custom-1")
    e2 = engine.start("standard_support", ticket.id, "admin", idempotency_key="custom-1")
    assert e1["id"] == e2["id"]


def test_unknown_workflow_and_ticket(engine, ticket):
    with pytest.raises(ValueError):
        engine.start("does_not_exist", ticket.id, "admin")
    with pytest.raises(ValueError):
        engine.start("standard_support", "TCK-99999", "admin")


def test_retry_then_success(engine, ticket):
    calls = {"n": 0}

    def flaky(ctx):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient failure")
        return {"ok": True}

    engine.definitions["flaky_wf"] = WorkflowDefinition("flaky_wf", "Flaky", "", [
        StepSpec("flaky_step", flaky, max_attempts=3),
    ])
    execution = engine.start("flaky_wf", ticket.id, "admin")
    assert execution["status"] == "completed"
    steps = engine.workflows.steps(execution["id"])
    attempts = [s for s in steps if s["step_name"] == "flaky_step"]
    assert [s["attempt"] for s in attempts] == [1, 2, 3]
    assert [s["status"] for s in attempts] == ["failed", "failed", "completed"]


def test_failure_after_max_attempts(engine, ticket):
    def always_fails(ctx):
        raise RuntimeError("permanent failure")

    engine.definitions["bad_wf"] = WorkflowDefinition("bad_wf", "Bad", "", [
        StepSpec("bad_step", always_fails, max_attempts=2),
    ])
    execution = engine.start("bad_wf", ticket.id, "admin")
    assert execution["status"] == "failed"
    assert "bad_step" in execution["error"]
    # Terminal executions are idempotent no-ops.
    again = engine.run(execution["id"])
    assert again["status"] == "failed"


def test_access_workflow_pauses_for_approval(engine, app):
    ticket = engine.tickets.create("Access request", "I need access to the finance shared drive for the audit.", "EMP-0001")
    execution = engine.start("access_request", ticket.id, "admin")
    assert execution["status"] == "awaiting_approval"
    assert execution["current_step"] == "manager_approval"
    pending = engine.workflows.list_approvals(status="pending")
    assert any(a["execution_id"] == execution["id"] for a in pending)


def test_approval_approve_resumes_and_completes(engine, ticket):
    ticket = engine.tickets.create("Access request", "I need access to the finance shared drive for the audit.", "EMP-0001")
    execution = engine.start("access_request", ticket.id, "admin")
    approval = engine.workflows.pending_approval_for_step(execution["id"], "manager_approval")
    engine.workflows.decide_approval(approval["id"], "approved", "admin", "verified")
    resumed = engine.run(execution["id"])
    assert resumed["status"] == "completed"
    context = json.loads(resumed["context"])
    assert context["approval_decision"] == "approved"
    refreshed = engine.tickets.get(ticket.id)
    assert "provisioning task" in refreshed.resolution_notes.lower()
    assert refreshed.status == "in_progress"  # never auto-provisioned/closed


def test_approval_reject_closes_request(engine, ticket):
    ticket = engine.tickets.create("Access request", "I need access to the finance shared drive for the audit.", "EMP-0001")
    execution = engine.start("access_request", ticket.id, "admin")
    approval = engine.workflows.pending_approval_for_step(execution["id"], "manager_approval")
    engine.workflows.decide_approval(approval["id"], "rejected", "admin", "not justified")
    resumed = engine.run(execution["id"])
    assert resumed["status"] == "completed"
    refreshed = engine.tickets.get(ticket.id)
    assert refreshed.status == "cancelled"
    assert "rejected" in refreshed.resolution_notes.lower()


def test_security_workflow_checkpoint(engine):
    ticket = engine.tickets.create("Phishing report", "Suspicious email with a link asking for credentials.", "EMP-0002")
    execution = engine.start("security_incident", ticket.id, "admin")
    assert execution["status"] == "awaiting_approval"
    refreshed = engine.tickets.get(ticket.id)
    assert refreshed.priority == "critical"
    assert refreshed.assigned_team == "security"
    approval = engine.workflows.pending_approval_for_step(execution["id"], "security_lead_approval")
    engine.workflows.decide_approval(approval["id"], "approved", "admin", "contained")
    resumed = engine.run(execution["id"])
    assert resumed["status"] == "completed"
    assert engine.tickets.get(ticket.id).status == "resolved"


def test_low_confidence_triggers_review_checkpoint(engine, settings):
    # Vague ticket → low rule confidence → mock LLM also low → human review step.
    ticket = engine.tickets.create("Something vague", "It was a bit odd yesterday, not sure what happened exactly.", "EMP-0001")
    execution = engine.start("standard_support", ticket.id, "admin")
    assert execution["status"] == "awaiting_approval"
    assert execution["current_step"] == "human_triage_review"


def test_conditional_steps_skipped(engine, ticket):
    seen = []

    def record(ctx):
        seen.append(ctx.execution["id"])
        return {}

    engine.definitions["cond_wf"] = WorkflowDefinition("cond_wf", "Cond", "", [
        StepSpec("always", record),
        StepSpec("never", record, condition=lambda c: False),
    ])
    execution = engine.start("cond_wf", ticket.id, "admin")
    assert execution["status"] == "completed"
    steps = engine.workflows.steps(execution["id"])
    skipped = [s for s in steps if s["status"] == "skipped"]
    assert len(skipped) == 1 and skipped[0]["step_name"] == "never"


def test_audit_trail_written(engine, ticket):
    engine.start("standard_support", ticket.id, "admin")
    actions = [a["action"] for a in engine.audit.recent()]
    assert "workflow.started" in actions
    assert "workflow.completed" in actions


def test_notifications_recorded_in_outbox(engine, ticket):
    engine.start("standard_support", ticket.id, "admin")
    outbox = engine.notifications.outbox()
    channels = {o["channel"] for o in outbox}
    assert "teams" in channels and "power_automate" in channels
    assert all(o["mode"] == "mock" for o in outbox)
