"""Concrete step handlers used by the workflow definitions.

Handlers are small, deterministic functions. AI output only ever flows through
the classification service (validated, thresholded, review-flagged); no handler
performs destructive or employment-related actions.
"""
from __future__ import annotations

from typing import Any

from backend.models import STATUS_TRANSITIONS, TicketStatus
from backend.workflows.engine import StepContext


def _transition(ctx: StepContext, ticket_id: str, target: TicketStatus, note: str = "") -> str:
    """Move a ticket to ``target`` only if the transition is legal; otherwise keep state."""
    ticket = ctx.tickets.get(ticket_id)
    if ticket is None:
        raise ValueError(f"Ticket {ticket_id} disappeared")
    current = TicketStatus(ticket.status)
    if current == target:
        return ticket.status
    if target not in STATUS_TRANSITIONS[current]:
        return ticket.status  # never force an illegal transition
    ctx.tickets.set_status(ticket_id, target.value, ctx.actor, note)
    return target.value


def validate_input(ctx: StepContext) -> dict[str, Any]:
    ticket = ctx.tickets.get(ctx.execution["ticket_id"])
    if ticket is None:
        raise ValueError("Ticket not found")
    if len(ticket.title.strip()) < 5 or len(ticket.description.strip()) < 10:
        raise ValueError("Ticket title/description too short for triage")
    ctx.context["validated"] = True
    return {"ticket_id": ticket.id, "title": ticket.title}


def classify_ticket(ctx: StepContext) -> dict[str, Any]:
    ticket = ctx.tickets.get(ctx.execution["ticket_id"])
    assert ticket is not None
    result = ctx.classification.classify(ticket.title, ticket.description, ticket.id)
    ctx.context["classification"] = result.model_dump(mode="json")
    ctx.context["needs_human_review"] = result.needs_human_review
    ctx.tickets.update_fields(ticket.id, ctx.actor, {
        "category": result.category.value, "priority": result.priority.value,
    })
    ctx.tickets.add_event(ticket.id, ctx.actor, "classified",
                          f"{result.source} → {result.category.value}/{result.priority.value} "
                          f"(confidence {result.confidence:.2f}, review={result.needs_human_review})")
    _transition(ctx, ticket.id, TicketStatus.triaged, "Automated triage")
    return {"category": result.category.value, "priority": result.priority.value,
            "confidence": result.confidence, "source": result.source,
            "needs_human_review": result.needs_human_review}


def assess_priority(ctx: StepContext) -> dict[str, Any]:
    classification = ctx.context.get("classification", {})
    priority = classification.get("priority", "medium")
    ticket_id = ctx.execution["ticket_id"]
    ctx.tickets.update_fields(ticket_id, ctx.actor, {"priority": priority})
    return {"priority": priority}


def suggest_team(ctx: StepContext) -> dict[str, Any]:
    classification = ctx.context.get("classification", {})
    team = classification.get("suggested_team", "service_desk")
    ctx.context["suggested_team"] = team
    return {"suggested_team": team}


def assign_team(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    team = ctx.context.get("suggested_team", "service_desk")
    ctx.tickets.update_fields(ticket_id, ctx.actor, {"assigned_team": team})
    _transition(ctx, ticket_id, TicketStatus.in_progress, f"Assigned to {team}")
    return {"assigned_team": team}


def notify_team(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    ticket = ctx.tickets.get(ticket_id)
    assert ticket is not None
    team = ctx.context.get("suggested_team", ticket.assigned_team or "service_desk")
    text = f"[{ticket.priority.upper()}] {ticket.id}: {ticket.title} — assigned to {team}"
    teams_result = ctx.notifications.notify("teams", {"text": text, "ticket_id": ticket.id, "team": team})
    flow_result = ctx.notifications.notify("power_automate", {
        "event": "ticket.assigned", "ticket_id": ticket.id, "title": ticket.title,
        "priority": ticket.priority, "category": ticket.category, "team": team,
    })
    return {"teams": teams_result, "power_automate": flow_result}


def start_resolution_tracking(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    ctx.tickets.add_event(ticket_id, ctx.actor, "resolution_tracking",
                          "Resolution tracking started; resolution time will be measured until closure.")
    return {"tracking": True}


def analytics_snapshot(ctx: StepContext) -> dict[str, Any]:
    from backend.services.analytics import compute_metrics

    metrics = compute_metrics(ctx.tickets.conn)
    ctx.context["analytics_snapshot"] = {
        "total_tickets": metrics["total_tickets"], "open_tickets": metrics["open_tickets"],
        "resolved_tickets": metrics["resolved_tickets"],
    }
    return ctx.context["analytics_snapshot"]


# --- Security incident specific -------------------------------------------

def classify_security(ctx: StepContext) -> dict[str, Any]:
    detail = classify_ticket(ctx)
    ticket_id = ctx.execution["ticket_id"]
    # Security reports are always handled by the security team at high/critical priority.
    ctx.tickets.update_fields(ticket_id, ctx.actor, {"category": "suspicious_email", "priority": "critical"})
    ctx.context["suggested_team"] = "security"
    classification = ctx.context.get("classification", {})
    classification.update({"category": "suspicious_email", "priority": "critical", "suggested_team": "security"})
    ctx.context["classification"] = classification
    detail.update({"category": "suspicious_email", "priority": "critical", "suggested_team": "security"})
    return detail


def notify_security(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    ticket = ctx.tickets.get(ticket_id)
    assert ticket is not None
    text = f"🚨 SECURITY INCIDENT {ticket.id} (CRITICAL): {ticket.title}. Security team engaged immediately."
    result = ctx.notifications.notify("teams", {"text": text, "ticket_id": ticket.id, "team": "security"})
    ctx.notifications.notify("power_automate", {
        "event": "security.incident", "ticket_id": ticket.id, "title": ticket.title, "priority": "critical",
    })
    return {"teams": result}


def containment_notes(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    decision = ctx.context.get("approval_decision", "approved")
    if decision == "approved":
        note = ("Containment confirmed by security lead. Suggested next steps (verify before acting): "
                "isolate affected mailbox/account, preserve evidence, reset credentials, scan endpoints.")
        ctx.tickets.update_fields(ticket_id, ctx.actor, {"resolution_notes": note})
        _transition(ctx, ticket_id, TicketStatus.resolved, "Security lead approved containment")
        return {"decision": decision, "status": "resolved"}
    ctx.tickets.add_event(ticket_id, ctx.actor, "escalated",
                          f"Security lead rejected containment: {ctx.context.get('approval_note', '')}. Escalate to SOC manager.")
    return {"decision": decision, "escalated": True}


# --- Access request specific -------------------------------------------------

def classify_access(ctx: StepContext) -> dict[str, Any]:
    detail = classify_ticket(ctx)
    ticket_id = ctx.execution["ticket_id"]
    ctx.tickets.update_fields(ticket_id, ctx.actor, {"category": "account_access"})
    ctx.context["suggested_team"] = "access_management"
    detail["category"] = "account_access"
    return detail


def create_provisioning_task(ctx: StepContext) -> dict[str, Any]:
    """Approved access requests create a HUMAN task — the system never provisions access itself."""
    ticket_id = ctx.execution["ticket_id"]
    note = (f"Access request approved by {ctx.context.get('approval_decided_by', 'approver')}. "
            "Provisioning task created for the access_management team. "
            "A human operator must verify entitlements and perform the actual provisioning.")
    ctx.tickets.update_fields(ticket_id, ctx.actor, {"resolution_notes": note, "assigned_team": "access_management"})
    _transition(ctx, ticket_id, TicketStatus.in_progress, "Approved — provisioning task created")
    ctx.notifications.notify("teams", {
        "text": f"Access provisioning task for {ticket_id} (approved). Human action required.",
        "ticket_id": ticket_id, "team": "access_management",
    })
    return {"provisioning_task": True, "auto_provisioned": False}


def close_rejected_request(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    note = f"Access request rejected: {ctx.context.get('approval_note', 'no reason given')}"
    ctx.tickets.update_fields(ticket_id, ctx.actor, {"resolution_notes": note})
    ticket = ctx.tickets.get(ticket_id)
    assert ticket is not None
    if TicketStatus(ticket.status) in (TicketStatus.triaged, TicketStatus.pending_approval):
        _transition(ctx, ticket_id, TicketStatus.cancelled, note)
    ctx.tickets.add_event(ticket_id, ctx.actor, "rejected", note)
    return {"rejected": True}


def notify_requester(ctx: StepContext) -> dict[str, Any]:
    ticket_id = ctx.execution["ticket_id"]
    ticket = ctx.tickets.get(ticket_id)
    assert ticket is not None
    decision = ctx.context.get("approval_decision", "n/a")
    result = ctx.notifications.notify("power_automate", {
        "event": "ticket.requester_update", "ticket_id": ticket.id,
        "requester_id": ticket.requester_id, "status": ticket.status, "approval_decision": decision,
    })
    return {"power_automate": result}
