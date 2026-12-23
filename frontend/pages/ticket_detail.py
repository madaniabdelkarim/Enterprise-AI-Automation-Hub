"""Ticket Details — full record, audit history, workflows, resolution."""
from __future__ import annotations

import streamlit as st

from frontend.api_client import client, is_tech, show_error
from frontend.theme import empty_state, page_header, priority_badge, status_badge

page_header("Ticket Details", "Complete record with audit history and workflow executions")
api = client()

ticket_id = st.session_state.get("selected_ticket")
if not ticket_id:
    ok, tickets = api.get("/api/tickets", limit=100)
    if ok and tickets:
        ticket_id = st.selectbox("Select a ticket", [t["id"] for t in tickets])
        st.session_state.selected_ticket = ticket_id
    else:
        empty_state("No ticket selected. Go to Ticket Management first.")
        st.stop()

ok, ticket = api.get(f"/api/tickets/{ticket_id}")
if not ok:
    show_error(ticket)
    st.stop()

st.markdown(f"## {ticket['id']} — {ticket['title']}")
st.markdown(priority_badge(ticket["priority"]) + status_badge(ticket["status"]), unsafe_allow_html=True)

c1, c2, c3, c4 = st.columns(4)
c1.markdown(f"**Category**\n\n{ticket['category']}")
c2.markdown(f"**Team**\n\n{ticket['assigned_team'] or 'unassigned'}")
c3.markdown(f"**Requester**\n\n{ticket['requester_id']}")
c4.markdown(f"**Created**\n\n{ticket['created_at'][:16].replace('T', ' ')}")

st.markdown("### Description")
st.write(ticket["description"])
if ticket["resolution_notes"]:
    st.markdown("### Resolution notes")
    st.info(ticket["resolution_notes"])

left, right = st.columns(2)
with left:
    st.markdown("### Audit history")
    ok, events = api.get(f"/api/tickets/{ticket_id}/events")
    if ok and events:
        for e in reversed(events):
            st.markdown(f'<div class="eah-step"><strong>{e["action"]}</strong> · {e["actor"]} '
                        f'<span class="eah-muted">{e["created_at"][:19].replace("T", " ")}</span><br>'
                        f'<span class="eah-muted">{str(e["detail"])[:200]}</span></div>', unsafe_allow_html=True)
    else:
        empty_state("No events recorded.")
with right:
    st.markdown("### Workflow executions")
    ok, executions = api.get("/api/workflows/executions", ticket_id=ticket_id)
    if ok and executions:
        for e in executions:
            st.markdown(f'<div class="eah-step"><strong>{e["workflow_key"]}</strong> — {e["status"]}'
                        f'<br><span class="eah-muted">{e["id"]} · started by {e["started_by"]}</span></div>',
                        unsafe_allow_html=True)
    else:
        empty_state("No workflow has run on this ticket yet.")

if is_tech():
    st.markdown("### Update ticket")
    with st.form("update_ticket"):
        new_status = st.selectbox("Status", ["triaged", "in_progress", "pending_approval", "resolved", "closed", "cancelled"])
        note = st.text_input("Note")
        notes = st.text_area("Resolution notes", value=ticket["resolution_notes"], height=100)
        submitted = st.form_submit_button("Save changes", type="primary")
    if submitted:
        ok1, d1 = api.patch(f"/api/tickets/{ticket_id}", {"resolution_notes": notes})
        ok2, d2 = api.post(f"/api/tickets/{ticket_id}/status", {"status": new_status, "note": note})
        if ok1 and ok2:
            st.success("Ticket updated.")
            st.rerun()
        else:
            show_error(d1 if not ok1 else d2)
