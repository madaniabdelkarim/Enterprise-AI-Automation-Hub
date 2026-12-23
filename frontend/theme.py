"""Fluent 2-inspired design tokens and shared UI helpers (light enterprise theme)."""
from __future__ import annotations

import streamlit as st

# Microsoft Fluent 2 inspired palette (neutral + brand blue).
TOKENS = {
    "brand": "#0F6CBD",
    "brand_hover": "#115EA3",
    "bg": "#FAF9F8",
    "card": "#FFFFFF",
    "border": "#E1DFDD",
    "text": "#242424",
    "muted": "#616161",
    "success": "#107C10",
    "warning": "#CA5010",
    "danger": "#D13438",
    "radius": "8px",
}

PRIORITY_COLORS = {"low": "#107C10", "medium": "#0F6CBD", "high": "#CA5010", "critical": "#D13438"}
STATUS_COLORS = {
    "new": "#616161", "triaged": "#0F6CBD", "in_progress": "#CA5010",
    "pending_approval": "#8764B8", "resolved": "#107C10", "closed": "#424242", "cancelled": "#D13438",
}

CSS = """
<style>
:root {
  --eah-brand: #0F6CBD; --eah-bg: #FAF9F8; --eah-card: #FFFFFF;
  --eah-border: #E1DFDD; --eah-text: #242424; --eah-muted: #616161;
}
html, body, [class*="css"] { font-family: 'Segoe UI', 'Segoe UI Variable', system-ui, sans-serif; }
.stApp { background-color: var(--eah-bg); }
h1, h2, h3 { color: var(--eah-text); font-weight: 600; letter-spacing: -0.01em; }
h1 { font-size: 1.6rem; } h2 { font-size: 1.25rem; } h3 { font-size: 1.05rem; }
div[data-testid="stMetric"] {
  background: var(--eah-card); border: 1px solid var(--eah-border);
  border-radius: 8px; padding: 14px 16px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);
}
div[data-testid="stMetricLabel"] { color: var(--eah-muted); font-size: 0.8rem; }
.eah-card {
  background: var(--eah-card); border: 1px solid var(--eah-border); border-radius: 8px;
  padding: 16px 18px; margin-bottom: 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.04);
}
.eah-badge {
  display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.75rem;
  font-weight: 600; color: white; margin-right: 6px;
}
.eah-muted { color: var(--eah-muted); font-size: 0.85rem; }
.eah-step {
  background: var(--eah-card); border: 1px solid var(--eah-border); border-left: 4px solid var(--eah-brand);
  border-radius: 6px; padding: 8px 12px; margin: 4px 0; font-size: 0.9rem;
}
.eah-arrow { text-align: center; color: var(--eah-muted); font-size: 0.8rem; line-height: 1; }
.stButton > button {
  border-radius: 6px; border: 1px solid var(--eah-border); font-weight: 600;
}
.stButton > button[kind="primary"] { background: var(--eah-brand); border-color: var(--eah-brand); }
div[data-testid="stSidebar"] { background: #F3F2F1; border-right: 1px solid var(--eah-border); }
.eah-empty {
  text-align: center; color: var(--eah-muted); padding: 32px; border: 1px dashed var(--eah-border);
  border-radius: 8px; background: var(--eah-card);
}
</style>
"""


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def badge(text: str, color: str) -> str:
    return f'<span class="eah-badge" style="background:{color}">{text}</span>'


def priority_badge(priority: str) -> str:
    return badge(priority.upper(), PRIORITY_COLORS.get(priority, "#616161"))


def status_badge(status: str) -> str:
    return badge(status.replace("_", " ").upper(), STATUS_COLORS.get(status, "#616161"))


def card(title: str, body_html: str) -> None:
    st.markdown(f'<div class="eah-card"><strong>{title}</strong><div>{body_html}</div></div>',
                unsafe_allow_html=True)


def empty_state(message: str) -> None:
    st.markdown(f'<div class="eah-empty">{message}</div>', unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f"# {title}")
    if subtitle:
        st.markdown(f'<div class="eah-muted">{subtitle}</div>', unsafe_allow_html=True)
    st.write("")
