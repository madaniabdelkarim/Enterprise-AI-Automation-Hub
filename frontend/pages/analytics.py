"""Analytics — full metrics, filters, exports, explicit estimate assumptions."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import client, is_admin, is_tech, show_error
from frontend.theme import page_header

page_header("Analytics", "Business metrics computed from real application data (pandas)")
api = client()

f1, f2, f3 = st.columns(3)
category = f1.selectbox("Category filter", ["", "account_access", "password_reset", "vpn", "network",
                                            "software_install", "hardware", "suspicious_email", "other"])
priority = f2.selectbox("Priority filter", ["", "low", "medium", "high", "critical"])
team = f3.selectbox("Team filter", ["", "service_desk", "infrastructure", "security",
                                    "endpoint_support", "access_management"])

ok, m = api.get("/api/analytics/metrics", category=category or None, priority=priority or None, team=team or None)
if not ok:
    show_error(m)
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total", m["total_tickets"])
c2.metric("Open", m["open_tickets"])
c3.metric("Resolved/closed", m["resolved_tickets"])
c4.metric("Avg resolution (h)", m["avg_resolution_hours"] if m["avg_resolution_hours"] is not None else "—")

left, right = st.columns(2)
with left:
    st.markdown("### By priority")
    if m["tickets_by_priority"]:
        df = pd.DataFrame({"priority": list(m["tickets_by_priority"]), "count": list(m["tickets_by_priority"].values())})
        fig = px.pie(df, names="priority", values="count", hole=0.55,
                     color="priority", color_discrete_map={"low": "#107C10", "medium": "#0F6CBD",
                                                           "high": "#CA5010", "critical": "#D13438"})
        fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=300,
                          paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)
with right:
    st.markdown("### By status")
    if m["tickets_by_status"]:
        df = pd.DataFrame({"status": list(m["tickets_by_status"]), "count": list(m["tickets_by_status"].values())})
        fig = px.bar(df, x="status", y="count", color_discrete_sequence=["#0F6CBD"])
        fig.update_layout(margin=dict(l=10, r=10, t=10, b=10), height=300,
                          plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)

st.markdown("### Automation & AI metrics")
a1, a2, a3, a4, a5 = st.columns(5)
a1.metric("Executions", m["workflow_executions"])
a2.metric("Success rate", f"{m['workflow_success_rate']:.0%}" if m["workflow_success_rate"] is not None else "—")
a3.metric("Failure rate", f"{m['workflow_failure_rate']:.0%}" if m["workflow_failure_rate"] is not None else "—")
a4.metric("Approval rate", f"{m['human_approval_rate']:.0%}")
a5.metric("AI acceptance", f"{m['ai_classification_acceptance_rate']:.0%}"
          if m["ai_classification_acceptance_rate"] is not None else "—")

st.markdown("### Estimated time saved")
st.metric("Estimated hours saved ⚠️ ESTIMATE", m["estimated_time_saved_hours"])
with st.expander("Explicit assumptions behind this estimate"):
    st.json(m["time_saved_assumptions"])
st.caption("This is a planning estimate for the fictional demo company, not a measured performance improvement.")

if is_tech():
    st.markdown("### Export")
    ok, csv_text = api.get("/api/analytics/export.csv")
    if ok:
        st.download_button("⬇ Download tickets CSV (Power BI ready)", csv_text,
                           file_name="tickets_export.csv", mime="text/csv")
    else:
        show_error(csv_text)

if is_admin():
    st.markdown("### AI call metadata (admin)")
    ok, ai = api.get("/api/analytics/ai-logs")
    if ok:
        s = ai["stats"]
        st.markdown(f"Calls: **{s['calls']}** · tokens: **{s['tokens']}** · estimated cost: **${s['total_cost']:.4f}** "
                    f"· fallbacks: **{s['fallbacks']}** · accepted: **{s['accepted']}**")
        if ai["recent"]:
            st.dataframe(pd.DataFrame(ai["recent"]), use_container_width=True, hide_index=True, height=240)
    st.markdown("### Audit log (admin)")
    ok, audit = api.get("/api/analytics/audit", limit=100)
    if ok and audit:
        st.dataframe(pd.DataFrame(audit), use_container_width=True, hide_index=True, height=240)
