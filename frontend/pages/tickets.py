"""Ticket Management — create, filter, search, assign, classify, run workflows."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.api_client import client, is_tech, show_error
from frontend.theme import empty_state, page_header, priority_badge, status_badge

page_header("Ticket Management", "Create, search and triage IT support tickets")
api = client()
user = st.session_state.user

with st.expander("➕ Create a new ticket", expanded=False):
    with st.form("create_ticket"):
        title = st.text_input("Title", max_chars=200)
        description = st.text_area("Description", max_chars=5000, height=120)
        requester = st.text_input("Requester identifier (synthetic)",
                                  value=user["username"] if user["role"] == "requester" else "EMP-0001")
        submitted = st.form_submit_button("Create ticket", type="primary")
    if submitted:
        ok, data = api.post("/api/tickets", {"title": title, "description": description, "requester_id": requester})
        if ok:
            st.success(f"Ticket {data['id']} created.")
            st.session_state.selected_ticket = data["id"]
        else:
            show_error(data)

st.markdown("### Search & filter")
f1, f2, f3, f4, f5 = st.columns(5)
status = f1.selectbox("Status", ["", "new", "triaged", "in_progress", "pending_approval", "resolved", "closed", "cancelled"])
category = f2.selectbox("Category", ["", "account_access", "password_reset", "vpn", "network", "software_install",
                                     "hardware", "suspicious_email", "other"])
priority = f3.selectbox("Priority", ["", "low", "medium", "high", "critical"])
team = f4.selectbox("Team", ["", "service_desk", "infrastructure", "security", "endpoint_support", "access_management"])
query = f5.text_input("Search text / ID")

ok, tickets = api.get("/api/tickets", status=status or None, category=category or None,
                      priority=priority or None, team=team or None, q=query or None, limit=200)
if not ok:
    show_error(tickets)
    st.stop()
if not tickets:
    empty_state("No tickets match the current filters.")
    st.stop()

df = pd.DataFrame(tickets)[["id", "title", "category", "priority", "status", "assigned_team", "requester_id", "created_at"]]
st.dataframe(df, use_container_width=True, hide_index=True, height=320)

selected = st.selectbox("Open ticket", [t["id"] for t in tickets],
                        index=0 if "selected_ticket" not in st.session_state else
                        max(0, [t["id"] for t in tickets].index(st.session_state.selected_ticket))
                        if st.session_state.selected_ticket in [t["id"] for t in tickets] else 0)
st.session_state.selected_ticket = selected
ticket = next(t for t in tickets if t["id"] == selected)

st.markdown(f"### {ticket['id']} — {ticket['title']}")
st.markdown(priority_badge(ticket["priority"]) + status_badge(ticket["status"]), unsafe_allow_html=True)
st.markdown(f'<div class="eah-muted">Category: {ticket["category"]} · Team: {ticket["assigned_team"] or "unassigned"} '
            f'· Requester: {ticket["requester_id"]}</div>', unsafe_allow_html=True)
st.write(ticket["description"])

if st.button("Open full details →"):
    st.switch_page("frontend/pages/ticket_detail.py")

if is_tech():
    st.markdown("### Technician actions")
    a1, a2, a3 = st.columns(3)
    with a1:
        if st.button("🤖 Run AI classification", use_container_width=True):
            ok, result = api.post(f"/api/tickets/{selected}/classify")
            if ok:
                st.json(result)
                if result.get("needs_human_review"):
                    st.warning("Low confidence or injection flag — human review required before automation proceeds.")
            else:
                show_error(result)
    with a2:
        wf = st.selectbox("Workflow", ["standard_support", "security_incident", "access_request"], label_visibility="collapsed")
        if st.button("▶ Start workflow", use_container_width=True):
            ok, execution = api.post("/api/workflows/start", {"workflow_key": wf, "ticket_id": selected})
            if ok:
                st.success(f"Execution {execution['id']}: {execution['status']}")
            else:
                show_error(execution)
    with a3:
        new_team = st.selectbox("Assign to team", ["service_desk", "infrastructure", "security",
                                                   "endpoint_support", "access_management"], label_visibility="collapsed")
        if st.button("Assign", use_container_width=True):
            ok, data = api.post(f"/api/tickets/{selected}/assign", {"team": new_team})
            if ok:
                st.success(f"Assigned to {new_team}.")
            else:
                show_error(data)
