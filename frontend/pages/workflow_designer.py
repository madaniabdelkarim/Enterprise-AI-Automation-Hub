"""Workflow Designer — inspect definitions and trigger real executions."""
from __future__ import annotations

import streamlit as st

from frontend.api_client import client, is_tech, show_error
from frontend.theme import empty_state, page_header

page_header("Workflow Designer", "Configurable deterministic workflows — definitions are code (backend/workflows/definitions.py)")
api = client()

ok, definitions = api.get("/api/workflows/definitions")
if not ok:
    show_error(definitions)
    st.stop()

for d in definitions:
    with st.expander(f"🧩 {d['name']}  (`{d['key']}`)", expanded=(d["key"] == "standard_support")):
        st.markdown(f'<div class="eah-muted">{d["description"]}</div>', unsafe_allow_html=True)
        st.write("")
        for i, step in enumerate(d["steps"]):
            markers = []
            if step["requires_approval"]:
                markers.append("👤 human approval")
            if step["conditional"]:
                markers.append("⑂ conditional")
            if step["max_attempts"] > 1:
                markers.append(f"↻ {step['max_attempts']} attempts")
            marker_text = f' <span class="eah-muted">({" · ".join(markers)})</span>' if markers else ""
            st.markdown(f'<div class="eah-step"><strong>{i+1}. {step["name"]}</strong>{marker_text}<br>'
                        f'<span class="eah-muted">{step["description"]}</span></div>', unsafe_allow_html=True)
            if i < len(d["steps"]) - 1:
                st.markdown('<div class="eah-arrow">↓</div>', unsafe_allow_html=True)
        st.caption("Approval reasons: " + "; ".join(
            s["approval_reason"] for s in d["steps"] if s["requires_approval"]) or "No approval checkpoints.")

if is_tech():
    st.markdown("### Run a workflow")
    ok, tickets = api.get("/api/tickets", limit=200)
    if ok and tickets:
        with st.form("run_workflow"):
            wf = st.selectbox("Workflow", [d["key"] for d in definitions])
            tid = st.selectbox("Ticket", [f"{t['id']} — {t['title'][:60]}" for t in tickets])
            idem = st.text_input("Idempotency key (optional — prevents duplicate runs)",
                                 help="Leave empty for the default key '<workflow>:<ticket>'. "
                                      "Re-using a key returns the existing execution instead of duplicating work.")
            submitted = st.form_submit_button("▶ Execute", type="primary")
        if submitted:
            ticket_id = tid.split(" — ")[0]
            payload = {"workflow_key": wf, "ticket_id": ticket_id}
            if idem.strip():
                payload["idempotency_key"] = idem.strip()
            ok, execution = api.post("/api/workflows/start", payload)
            if ok:
                st.success(f"Execution {execution['id']} → status: {execution['status']}")
                if execution["status"] == "awaiting_approval":
                    st.info("Paused at a human approval checkpoint — decide it in the Approvals Center.")
                st.json(execution)
            else:
                show_error(execution)
    else:
        empty_state("Create a ticket first.")
else:
    st.info("Requesters can view workflow definitions; execution requires a technician or administrator role.")
