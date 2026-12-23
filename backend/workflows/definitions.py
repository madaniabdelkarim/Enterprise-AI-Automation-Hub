"""The three shipped workflow definitions.

A. standard_support  — routine IT request, fully automated unless review is needed.
B. security_incident — critical security report with a security-lead checkpoint.
C. access_request    — access grant requiring manager approval (never auto-provisioned).

Adding a workflow = writing step handlers + a WorkflowDefinition here; the
engine, API, UI and history pick it up automatically.
"""
from __future__ import annotations

from backend.workflows import steps
from backend.workflows.engine import StepSpec, WorkflowDefinition

STANDARD_SUPPORT = WorkflowDefinition(
    key="standard_support",
    name="Standard IT support request",
    description="Validate → classify → prioritize → suggest team → (human review if low confidence) "
                "→ assign → notify → track resolution → update analytics.",
    steps=[
        StepSpec("validate_input", steps.validate_input, description="Check ticket exists and has usable content"),
        StepSpec("classify", steps.classify_ticket, description="Hybrid rules + LLM classification with validation"),
        StepSpec("assess_priority", steps.assess_priority, description="Apply assessed priority"),
        StepSpec("suggest_team", steps.suggest_team, description="Choose the support team"),
        StepSpec("human_triage_review", steps.suggest_team, requires_approval=True,
                 approval_reason="AI confidence is low or injection was flagged — a human must confirm triage.",
                 condition=lambda c: bool(c.get("needs_human_review")),
                 description="Approval checkpoint when AI confidence is insufficient"),
        StepSpec("assign_team", steps.assign_team, description="Assign ticket and move to in_progress"),
        StepSpec("notify_team", steps.notify_team, description="Teams + Power Automate notifications"),
        StepSpec("resolution_tracking", steps.start_resolution_tracking, description="Start resolution-time tracking"),
        StepSpec("analytics_snapshot", steps.analytics_snapshot, description="Refresh analytics counters"),
    ],
)

SECURITY_INCIDENT = WorkflowDefinition(
    key="security_incident",
    name="High-priority security incident",
    description="Validate → force critical/security triage → engage security team → notify → "
                "security-lead approval → containment notes or escalation → analytics.",
    steps=[
        StepSpec("validate_input", steps.validate_input, description="Check ticket exists and has usable content"),
        StepSpec("classify_security", steps.classify_security, description="Classify and force critical security handling"),
        StepSpec("assign_team", steps.assign_team, description="Assign to the security team"),
        StepSpec("notify_security", steps.notify_security, description="Immediate security notifications"),
        StepSpec("security_lead_approval", steps.containment_notes, requires_approval=True,
                 approval_reason="Security lead must confirm containment steps before the incident is resolved.",
                 description="Human checkpoint: confirm or reject containment"),
        StepSpec("analytics_snapshot", steps.analytics_snapshot, description="Refresh analytics counters"),
    ],
)

ACCESS_REQUEST = WorkflowDefinition(
    key="access_request",
    name="Access request with approval",
    description="Validate → classify as access → manager approval → provisioning task (human) "
                "or rejection closure → requester notification → analytics.",
    steps=[
        StepSpec("validate_input", steps.validate_input, description="Check ticket exists and has usable content"),
        StepSpec("classify_access", steps.classify_access, description="Classify as an access request"),
        StepSpec("manager_approval", steps.suggest_team, requires_approval=True,
                 approval_reason="A manager must approve the access grant. The system never provisions access automatically.",
                 description="Manager approval checkpoint"),
        StepSpec("create_provisioning_task", steps.create_provisioning_task,
                 condition=lambda c: c.get("approval_decision") == "approved",
                 description="Create a human provisioning task (no automatic access changes)"),
        StepSpec("close_rejected_request", steps.close_rejected_request,
                 condition=lambda c: c.get("approval_decision") == "rejected",
                 description="Close rejected requests with a reason"),
        StepSpec("notify_requester", steps.notify_requester, description="Notify the requester of the outcome"),
        StepSpec("analytics_snapshot", steps.analytics_snapshot, description="Refresh analytics counters"),
    ],
)

DEFINITIONS: dict[str, WorkflowDefinition] = {
    STANDARD_SUPPORT.key: STANDARD_SUPPORT,
    SECURITY_INCIDENT.key: SECURITY_INCIDENT,
    ACCESS_REQUEST.key: ACCESS_REQUEST,
}
