"""Settings & Integrations — honest status of every optional connector."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from frontend.api_client import client, is_admin, show_error
from frontend.theme import page_header

page_header("Settings & Integrations", "Microsoft ecosystem adapters — mock by default, live only with real credentials")
api = client()

ok, statuses = api.get("/api/integrations/status")
if not ok:
    show_error(statuses)
    st.stop()

st.info("The core platform runs with **no Microsoft licences**. Adapters in `mock` mode record everything locally. "
        "`live` mode activates only when credentials are configured — live paths are implemented but untested "
        "without real credentials. See docs/MICROSOFT_INTEGRATIONS.md and docs/POWER_AUTOMATE_GUIDE.md.")

for s in statuses:
    mode_color = "#107C10" if s["mode"] == "live" else "#616161"
    st.markdown(
        f'<div class="eah-card"><strong>{s["display_name"]}</strong> '
        f'<span class="eah-badge" style="background:{mode_color}">{s["mode"].upper()}</span><br>'
        f'<span class="eah-muted">{s["setup_hint"]}</span></div>',
        unsafe_allow_html=True,
    )
    if is_admin():
        if st.button(f"Send test message via {s['channel']}", key=f"test_{s['channel']}"):
            ok, result = api.post("/api/integrations/test", {"channel": s["channel"]})
            if ok:
                (st.success if result["ok"] else st.error)(f"[{result['mode']}] {result['detail']}")
            else:
                show_error(result)

st.markdown("### Notification outbox")
ok, outbox = api.get("/api/integrations/outbox")
if ok and outbox:
    df = pd.DataFrame(outbox)[["id", "channel", "mode", "status", "created_at", "error"]]
    st.dataframe(df, use_container_width=True, hide_index=True, height=280)
else:
    st.caption("Outbox is empty (or requires technician role).")

st.markdown("### LLM configuration")
ok, health = api.get("/api/health")
if ok:
    st.markdown(f"- Active provider: `{health['llm_provider']}` (set `EAH_LLM_PROVIDER` in `.env`)")
st.markdown(
    "- `mock`: deterministic offline provider — no network, no cost, clearly labelled.\n"
    "- `openai_compatible`: any OpenAI-compatible endpoint (OpenAI, Azure OpenAI, Ollama, Groq…). "
    "Set `EAH_LLM_BASE_URL`, `EAH_LLM_API_KEY`, `EAH_LLM_MODEL`.\n"
    "- Ticket text sent to an external LLM leaves your machine — read docs/PRIVACY.md before enabling."
)

st.markdown("### Environment")
st.markdown("Configuration lives in `.env` (see `.env.example`). Secrets are never stored in the database "
            "and never committed. Passwords are PBKDF2-hashed; sessions use hashed random tokens.")
