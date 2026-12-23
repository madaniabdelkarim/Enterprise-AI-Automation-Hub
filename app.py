"""Enterprise AI Automation Hub — Streamlit entry point.

Run the backend first:  uvicorn backend.main:app --port 8000
Then the frontend:      streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from frontend.api_client import DEFAULT_BASE_URL, APIClient
from frontend.theme import apply_theme

st.set_page_config(page_title="Enterprise AI Automation Hub", page_icon="🏢", layout="wide")
apply_theme()

if "api_base_url" not in st.session_state:
    st.session_state.api_base_url = DEFAULT_BASE_URL


def login_view() -> None:
    st.markdown("# 🏢 Enterprise AI Automation Hub")
    st.markdown('<div class="eah-muted">Intelligent IT Operations & Workflow Automation Platform — '
                'Nexora Industries (fictional demo environment, synthetic data)</div>', unsafe_allow_html=True)
    st.write("")
    col1, col2 = st.columns([1, 1])
    with col1:
        with st.form("login"):
            st.markdown("### Sign in")
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)
        if submitted:
            api = APIClient(st.session_state.api_base_url)
            ok, data = api.post("/api/auth/login", {"username": username, "password": password})
            if ok:
                st.session_state.token = data["token"]
                st.session_state.user = data["user"]
                st.rerun()
            else:
                st.error(str(data)[:300])
    with col2:
        st.markdown("### Demo accounts (synthetic)")
        st.markdown(
            "| Role | Username | Password |\n|---|---|---|\n"
            "| Administrator | `admin` | `Admin#Demo2026` |\n"
            "| IT technician | `karim.tech` | `Tech#Demo2026` |\n"
            "| Requester | `sophie.martin` | `User#Demo2026` |"
        )
        st.info("Permissions are enforced by the backend API, not by this interface. "
                "Seed the database first: `python scripts/seed_data.py`")


def main_app() -> None:
    user = st.session_state.user
    with st.sidebar:
        st.markdown("### 🏢 Automation Hub")
        st.markdown(f"**{user['display_name']}**")
        st.markdown(f'<div class="eah-muted">Role: {user["role"]} · Team: {user["team"]}</div>',
                    unsafe_allow_html=True)
        if st.button("Sign out", use_container_width=True):
            APIClient(st.session_state.api_base_url, st.session_state.token).post("/api/auth/logout")
            st.session_state.pop("token", None)
            st.session_state.pop("user", None)
            st.rerun()
        st.divider()
        st.markdown('<div class="eah-muted">AI features are assistive. Important decisions always '
                    'require human approval. All demo data is synthetic.</div>', unsafe_allow_html=True)

    pages = [
        st.Page("frontend/pages/overview.py", title="Executive Overview", icon="📊", default=True),
        st.Page("frontend/pages/tickets.py", title="Ticket Management", icon="🎫"),
        st.Page("frontend/pages/ticket_detail.py", title="Ticket Details", icon="🔎"),
        st.Page("frontend/pages/workflow_designer.py", title="Workflow Designer", icon="🧩"),
        st.Page("frontend/pages/execution_history.py", title="Execution History", icon="🕘"),
        st.Page("frontend/pages/assistant.py", title="AI Assistant", icon="🤖"),
        st.Page("frontend/pages/approvals.py", title="Approvals Center", icon="✅"),
        st.Page("frontend/pages/analytics.py", title="Analytics", icon="📈"),
        st.Page("frontend/pages/settings.py", title="Settings & Integrations", icon="⚙️"),
    ]
    nav = st.navigation(pages)
    nav.run()


if "token" not in st.session_state:
    login_view()
else:
    main_app()
