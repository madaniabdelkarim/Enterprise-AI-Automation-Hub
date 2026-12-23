"""Approvals Center — human checkpoints for paused workflows."""
from __future__ import annotations

import streamlit as st

from frontend.api_client import client, is_tech, show_error
from frontend.theme import empty_state, page_header

page_header("Approvals Center", "Human oversight checkpoints — the AI never decides these alone")
api = client()

if not is_tech():
    st.info("Approvals are handled by technicians and administrators. You can track your tickets in Ticket Management.")
    st.stop()

tab_pending, tab_decided = st.tabs(["Pending", "Decided"])

with tab_pending:
    ok, approvals = api.get("/api/approvals", status_filter="pending")
    if not ok:
        show_error(approvals)
        st.stop()
    if not approvals:
        empty_state("🎉 No pending approvals. Workflows pause here when human judgment is required.")
    for a in approvals:
        with st.container():
            st.markdown(f'<div class="eah-card"><strong>{a["id"]}</strong> · step <code>{a["step_name"]}</code> · '
                        f'ticket <code>{a["ticket_id"]}</code><br>'
                        f'<span class="eah-muted">{a["reason"]}</span><br>'
                        f'<span class="eah-muted">Requested {a["requested_at"][:19].replace("T", " ")} · '
                        f'execution {a["execution_id"]}</span></div>', unsafe_allow_html=True)
            note = st.text_input("Decision note", key=f"note_{a['id']}")
            c1, c2, _ = st.columns([1, 1, 3])
            if c1.button("✅ Approve", key=f"ok_{a['id']}", type="primary"):
                ok, data = api.post(f"/api/approvals/{a['id']}/decide", {"decision": "approve", "note": note})
                if ok:
                    st.success(f"Approved. Execution resumed → {data['execution']['status']}")
                    st.rerun()
                else:
                    show_error(data)
            if c2.button("❌ Reject", key=f"no_{a['id']}"):
                ok, data = api.post(f"/api/approvals/{a['id']}/decide", {"decision": "reject", "note": note})
                if ok:
                    st.warning(f"Rejected. Execution → {data['execution']['status']}")
                    st.rerun()
                else:
                    show_error(data)

with tab_decided:
    ok, approvals = api.get("/api/approvals")
    if ok:
        decided = [a for a in approvals if a["status"] != "pending"]
        if decided:
            for a in decided:
                st.markdown(f'<div class="eah-step"><strong>{a["id"]}</strong> — {a["status"]} '
                            f'by {a["decided_by"]}<br><span class="eah-muted">{a["step_name"]} · '
                            f'{a["decision_note"] or "no note"}</span></div>', unsafe_allow_html=True)
        else:
            empty_state("No decided approvals yet.")
