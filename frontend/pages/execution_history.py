"""Workflow Execution History — every run, every step, every retry."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.api_client import client, show_error
from frontend.theme import empty_state, page_header

page_header("Execution History", "Complete, auditable record of workflow runs")
api = client()

f1, f2 = st.columns(2)
status = f1.selectbox("Status", ["", "pending", "running", "awaiting_approval", "completed", "failed", "cancelled"])
wf = f2.selectbox("Workflow", ["", "standard_support", "security_incident", "access_request"])

ok, executions = api.get("/api/workflows/executions", status_filter=status or None, workflow_key=wf or None)
if not ok:
    show_error(executions)
    st.stop()
if not executions:
    empty_state("No executions match the filters. Start a workflow from the Designer or Ticket Management.")
    st.stop()

df = pd.DataFrame(executions)[["id", "workflow_key", "ticket_id", "status", "current_step", "started_by", "created_at"]]
st.dataframe(df, use_container_width=True, hide_index=True)

selected = st.selectbox("Inspect execution", [e["id"] for e in executions])
ok, execution = api.get(f"/api/workflows/executions/{selected}")
if not ok:
    show_error(execution)
    st.stop()

st.markdown(f"### {execution['id']} — {execution['workflow_key']}")
st.markdown(f"**Status:** `{execution['status']}` · **Ticket:** `{execution['ticket_id']}` · "
            f"**Idempotency key:** `{execution['idempotency_key']}`")
if execution.get("error"):
    st.error(execution["error"])

st.markdown("#### Step history")
steps = execution.get("steps", [])
if steps:
    sdf = pd.DataFrame(steps)[["step_name", "attempt", "status", "duration_ms", "error", "started_at"]]
    st.dataframe(sdf, use_container_width=True, hide_index=True)
else:
    empty_state("No steps recorded.")

approvals = execution.get("approvals", [])
if approvals:
    st.markdown("#### Approval checkpoints")
    for a in approvals:
        st.markdown(f'<div class="eah-step"><strong>{a["step_name"]}</strong> — {a["status"]}<br>'
                    f'<span class="eah-muted">{a["reason"]}</span><br>'
                    f'<span class="eah-muted">decided by {a["decided_by"] or "—"}: {a["decision_note"]}</span></div>',
                    unsafe_allow_html=True)

with st.expander("Execution context (JSON)"):
    st.json(execution.get("context", {}))
