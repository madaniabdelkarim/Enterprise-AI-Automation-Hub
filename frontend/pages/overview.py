"""Executive Overview — KPIs and operational health at a glance."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import client, show_error
from frontend.theme import empty_state, page_header

page_header("Executive Overview", "Operational health of IT service management — Nexora Industries (synthetic demo data)")
api = client()

ok, m = api.get("/api/analytics/metrics")
if not ok:
    show_error(m)
    st.stop()

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total tickets", m["total_tickets"])
c2.metric("Open tickets", m["open_tickets"])
c3.metric("Resolved / closed", m["resolved_tickets"])
c4.metric("Avg resolution (h)", m["avg_resolution_hours"] if m["avg_resolution_hours"] is not None else "—")
c5.metric("Est. time saved (h) ⚠️", m["estimated_time_saved_hours"],
          help="ESTIMATE from explicit assumptions — see Analytics page. Not a measured improvement.")

st.write("")
left, right = st.columns(2)
with left:
    st.markdown("### Tickets by category")
    if m["tickets_by_category"]:
        df = pd.DataFrame({"category": list(m["tickets_by_category"]), "count": list(m["tickets_by_category"].values())})
        fig = px.bar(df, x="category", y="count", color="category",
                     color_discrete_sequence=["#0F6CBD", "#115EA3", "#2B88D8", "#616161", "#8764B8", "#CA5010", "#107C10", "#D13438"])
        fig.update_layout(showlegend=False, margin=dict(l=10, r=10, t=10, b=10), height=320,
                          plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)
    else:
        empty_state("No tickets yet. Create one from Ticket Management or run the seed script.")
with right:
    st.markdown("### Ticket volume over time")
    if m["volume_over_time"]:
        df = pd.DataFrame(m["volume_over_time"])
        fig = px.area(df, x="date", y="count", color_discrete_sequence=["#0F6CBD"])
        fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=320,
                          plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)
    else:
        empty_state("No volume data yet.")

st.markdown("### Automation health")
a1, a2, a3, a4 = st.columns(4)
a1.metric("Workflow executions", m["workflow_executions"])
a2.metric("Success rate", f"{m['workflow_success_rate']:.0%}" if m["workflow_success_rate"] is not None else "—")
a3.metric("Human approval rate", f"{m['human_approval_rate']:.0%}")
a4.metric("AI acceptance rate", f"{m['ai_classification_acceptance_rate']:.0%}"
          if m["ai_classification_acceptance_rate"] is not None else "—")

ok, approvals = api.get("/api/approvals", status_filter="pending")
if ok and approvals:
    st.warning(f"⏳ {len(approvals)} approval(s) waiting for a human decision — open the Approvals Center.")
elif ok:
    st.success("No pending approvals.")
