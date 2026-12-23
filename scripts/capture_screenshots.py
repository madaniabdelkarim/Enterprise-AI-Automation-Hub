"""Capture README screenshots from the running app (optional dev tool).

Requires:  pip install playwright && playwright install chromium
Run with backend (port 8000) and frontend (port 8501) already started:
    python scripts/capture_screenshots.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "screenshots"
BASE = "http://127.0.0.1:8501"

PAGES = [
    ("Executive Overview", "overview.png", "Total tickets"),
    ("Ticket Management", "tickets.png", "Search & filter"),
    ("Workflow Designer", "workflow_designer.png", "standard_support"),
    ("Approvals Center", "approvals.png", "Approvals Center"),
    ("Analytics", "analytics.png", "Automation & AI metrics"),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE, wait_until="networkidle")
        page.get_by_role("textbox", name="Username").fill("admin")
        page.get_by_role("textbox", name="Password").fill("Admin#Demo2026")
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_selector("text=Total tickets", timeout=30000)
        page.wait_for_timeout(1500)

        for nav_title, filename, marker in PAGES:
            page.get_by_role("link", name=nav_title).click()
            page.wait_for_selector(f"text={marker}", timeout=30000)
            page.wait_for_timeout(2000)
            page.screenshot(path=str(OUT / filename), full_page=False)
            print("captured", filename)

        # Assistant: ask a real question, then capture.
        page.get_by_role("link", name="AI Assistant").click()
        page.wait_for_selector("text=AI disclosure", timeout=30000)
        chat = page.get_by_placeholder("Ask about IT operations…")
        chat.fill("What are the most frequent IT incidents?")
        chat.press("Enter")
        page.wait_for_selector("text=Most frequent incident categories", timeout=30000)
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "assistant.png"), full_page=False)
        print("captured assistant.png")
        browser.close()
    print("done:", OUT)


if __name__ == "__main__":
    sys.exit(main())
