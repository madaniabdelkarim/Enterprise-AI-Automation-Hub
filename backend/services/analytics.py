"""Business analytics computed with pandas from real application data.

The "estimated time saved" metric is an ESTIMATE built from explicit,
documented assumptions (see TIME_SAVED_ASSUMPTIONS). It is not a measured
company performance improvement.
"""
from __future__ import annotations

import sqlite3
from typing import Any

import pandas as pd

# Explicit assumptions for the time-saved estimate.
# Minutes of manual triage/assignment/notification work assumed to be replaced
# by automation per RESOLVED ticket, by category. These are planning assumptions
# for the fictional demo company, not measurements.
TIME_SAVED_ASSUMPTIONS: dict[str, Any] = {
    "basis": "Assumed manual triage + assignment + notification minutes replaced by automation, per resolved ticket.",
    "minutes_per_category": {
        "account_access": 20, "password_reset": 10, "vpn": 25, "network": 25,
        "software_install": 30, "hardware": 35, "suspicious_email": 40, "other": 20,
    },
    "label": "ESTIMATE — based on the assumptions above, not measured performance.",
}

OPEN_STATUSES = ("new", "triaged", "in_progress", "pending_approval")


def compute_metrics(conn: sqlite3.Connection, *, category: str | None = None,
                    priority: str | None = None, team: str | None = None) -> dict[str, Any]:
    tickets = pd.read_sql_query("SELECT * FROM tickets", conn)
    if tickets.empty:
        tickets = pd.DataFrame(columns=["id", "category", "priority", "status", "assigned_team",
                                        "created_at", "resolved_at"])
    if category:
        tickets = tickets[tickets["category"] == category]
    if priority:
        tickets = tickets[tickets["priority"] == priority]
    if team:
        tickets = tickets[tickets["assigned_team"] == team]

    total = len(tickets)
    open_mask = tickets["status"].isin(OPEN_STATUSES)
    resolved_mask = tickets["status"].isin(["resolved", "closed"])

    avg_resolution_hours: float | None = None
    if resolved_mask.any():
        created = pd.to_datetime(tickets.loc[resolved_mask, "created_at"], format="ISO8601", utc=True)
        resolved = pd.to_datetime(tickets.loc[resolved_mask, "resolved_at"], format="ISO8601", utc=True)
        deltas = (resolved - created).dt.total_seconds() / 3600.0
        deltas = deltas[deltas >= 0]
        if len(deltas):
            avg_resolution_hours = round(float(deltas.mean()), 2)

    volume: list[dict[str, Any]] = []
    if total:
        days = pd.to_datetime(tickets["created_at"], format="ISO8601", utc=True).dt.date
        volume = [{"date": str(d), "count": int(n)} for d, n in days.value_counts().sort_index().items()]

    # Workflow metrics
    execs = pd.read_sql_query("SELECT id, status FROM workflow_executions", conn)
    n_exec = len(execs)
    completed = int((execs["status"] == "completed").sum()) if n_exec else 0
    failed = int((execs["status"] == "failed").sum()) if n_exec else 0
    finished = completed + failed
    approvals = pd.read_sql_query("SELECT DISTINCT execution_id FROM approvals", conn)
    approval_rate = round(len(approvals) / n_exec, 4) if n_exec else 0.0

    # AI classification acceptance
    ai = pd.read_sql_query("SELECT accepted FROM ai_logs WHERE purpose = 'classification'", conn)
    ai_acceptance = round(float(ai["accepted"].mean()), 4) if len(ai) else None

    # Estimated time saved (explicit assumptions)
    minutes_map = TIME_SAVED_ASSUMPTIONS["minutes_per_category"]
    resolved_tickets = tickets[resolved_mask]
    saved_minutes = int(sum(minutes_map.get(c, 20) for c in resolved_tickets["category"]))

    return {
        "total_tickets": total,
        "open_tickets": int(open_mask.sum()),
        "resolved_tickets": int(resolved_mask.sum()),
        "tickets_by_category": {str(k): int(v) for k, v in tickets["category"].value_counts().items()},
        "tickets_by_priority": {str(k): int(v) for k, v in tickets["priority"].value_counts().items()},
        "tickets_by_status": {str(k): int(v) for k, v in tickets["status"].value_counts().items()},
        "avg_resolution_hours": avg_resolution_hours,
        "volume_over_time": volume,
        "workflow_executions": n_exec,
        "workflow_success_rate": round(completed / finished, 4) if finished else None,
        "workflow_failure_rate": round(failed / finished, 4) if finished else None,
        "human_approval_rate": approval_rate,
        "ai_classification_acceptance_rate": ai_acceptance,
        "estimated_time_saved_hours": round(saved_minutes / 60.0, 1),
        "time_saved_assumptions": TIME_SAVED_ASSUMPTIONS,
    }


def tickets_dataframe(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query("SELECT * FROM tickets ORDER BY created_at DESC", conn)


def export_csv(conn: sqlite3.Connection) -> str:
    return tickets_dataframe(conn).to_csv(index=False)
