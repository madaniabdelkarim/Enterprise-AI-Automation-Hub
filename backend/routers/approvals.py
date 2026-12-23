"""Human approval checkpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from backend.models import ApprovalDecision, Role
from backend.repositories.audit import AuditRepository
from backend.repositories.workflows import WorkflowRepository
from backend.security import CurrentUser, DbDep
from backend.workflows.engine import WorkflowEngine

router = APIRouter(prefix="/api/approvals", tags=["approvals"])

# Technicians may confirm low-confidence triage; everything else needs an admin
# (playing the manager / security-lead role in this demonstration).
TECHNICIAN_APPROVABLE_STEPS = {"human_triage_review"}


@router.get("")
def list_approvals(conn: DbDep, user: CurrentUser, status_filter: str | None = None) -> list[dict]:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Approvals are for technicians/admins")
    approvals = WorkflowRepository(conn).list_approvals(status=status_filter)
    if user.role == Role.technician:
        approvals = [a for a in approvals if a["step_name"] in TECHNICIAN_APPROVABLE_STEPS]
    return approvals


@router.post("/{approval_id}/decide")
def decide(approval_id: str, body: ApprovalDecision, request: Request, conn: DbDep, user: CurrentUser) -> dict:
    if user.role == Role.requester:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requesters cannot decide approvals")
    repo = WorkflowRepository(conn)
    approval = repo.get_approval(approval_id)
    if approval is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approval not found")
    if approval["status"] != "pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Approval already decided")
    if user.role == Role.technician and approval["step_name"] not in TECHNICIAN_APPROVABLE_STEPS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This checkpoint requires an administrator")
    decided = repo.decide_approval(approval_id, {"approve": "approved", "reject": "rejected"}[body.decision],
                                   user.username, body.note)
    AuditRepository(conn).log(user.username, f"approval.{body.decision}", "approval", approval_id,
                              {"execution": approval["execution_id"], "note": body.note})
    # Resume the paused workflow deterministically.
    engine = WorkflowEngine(conn, request.app.state.settings)
    execution = engine.run(approval["execution_id"])
    return {"approval": decided, "execution": execution}
