"""Enterprise AI assistant grounded in real application data.

Safety design:
- The LLM NEVER writes or executes SQL. Intent routing selects from a fixed
  allow-list of approved backend functions that return verified facts.
- Answers carry source references (ticket IDs / table names).
- Facts and suggestions are separated; AI phrasing is disclosed.
- Prompt injection in the question is detected and refused.
- If no real LLM is configured, answers are deterministic templates built from
  the same facts (provider fallback).
"""
from __future__ import annotations

import json
import re
import sqlite3

from backend.ai.injection import detect_injection
from backend.ai.prompts import ASSISTANT_SYSTEM, assistant_user_prompt
from backend.ai.provider import LLMProvider, complete_with_fallback
from backend.config import Settings
from backend.models import AssistantAnswer
from backend.repositories.audit import AILogRepository

# Static troubleshooting knowledge base (suggestions, always labelled as such).
TROUBLESHOOTING_KB: dict[str, list[str]] = {
    "vpn": [
        "Verify the user's internet connection works outside the VPN client.",
        "Check VPN client version and re-authenticate (MFA token expiry is a common cause).",
        "Confirm the account is not locked and has VPN entitlements.",
        "Test an alternate gateway/region if the client supports it.",
        "Collect client logs and escalate to infrastructure if the tunnel still fails.",
    ],
    "password_reset": [
        "Verify the requester's identity through the approved channel.",
        "Check whether the account is locked vs. expired in the directory.",
        "Trigger a reset through the standard tooling; require MFA re-registration if policy says so.",
        "Confirm the user can sign in and document the reset.",
    ],
    "account_access": [
        "Identify the exact resource and error message.",
        "Check group membership / entitlements against the approved access matrix.",
        "Look for recent permission changes or conditional-access blocks.",
        "Route grant requests through the access_request workflow (manager approval).",
    ],
    "network": [
        "Determine scope: one device, one floor, or site-wide.",
        "Check link status / Wi-Fi association and IP configuration.",
        "Verify switch port and VLAN assignment for wired cases.",
        "Escalate site-wide issues to infrastructure as potential incidents.",
    ],
    "software_install": [
        "Confirm the software is on the approved catalogue and licensed.",
        "Check OS compatibility and admin-rights requirements.",
        "Deploy via endpoint management where possible; otherwise schedule manual install.",
    ],
    "hardware": [
        "Reproduce the fault and capture diagnostics (LEDs, beeps, device manager).",
        "Check warranty status and spare availability.",
        "Arrange repair/replacement and a loaner device if needed.",
    ],
    "suspicious_email": [
        "Do NOT click links or open attachments; preserve the message as evidence.",
        "Report to the security team via the security_incident workflow.",
        "If credentials were entered, reset them immediately and revoke sessions.",
        "Security team checks mail-flow logs for other recipients.",
    ],
    "other": [
        "Gather exact error messages, scope and recent changes.",
        "Check the knowledge base and similar past tickets.",
        "Route to the appropriate team with full context.",
    ],
}

INTENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("top_categories", re.compile(r"most (frequent|common)|top categor|frequent incidents|common incidents", re.I)),
    ("unresolved", re.compile(r"unresolved|still open|not resolved|remaining open|open tickets", re.I)),
    ("urgent", re.compile(r"urgent|critical attention|needs attention|high priority", re.I)),
    ("troubleshooting", re.compile(r"troubleshoot|how (do|can) (i|we) (fix|solve|resolve)|steps to", re.I)),
    ("vpn_causes", re.compile(r"vpn.*(cause|problem|issue)|cause.*vpn", re.I)),
    ("summarize", re.compile(r"summar|explain this (ticket|incident)|what happened", re.I)),
    ("resolution_report", re.compile(r"resolution report|draft.*report|closure report", re.I)),
    ("workflow_stats", re.compile(r"workflow.*(success|fail|stat|rate)|automation.*(stat|performance)", re.I)),
]


def detect_intent(question: str) -> str:
    for intent, pattern in INTENT_PATTERNS:
        if pattern.search(question):
            return intent
    return "general_overview"


class AssistantService:
    def __init__(self, conn: sqlite3.Connection, settings: Settings, provider: LLMProvider | None = None) -> None:
        self.conn = conn
        self.settings = settings
        self.provider = provider
        self.ai_logs = AILogRepository(conn)

    # ------------------------------------------------------- approved queries
    def _facts_top_categories(self) -> tuple[list[dict], list[str]]:
        rows = self.conn.execute(
            "SELECT category, COUNT(*) AS n FROM tickets GROUP BY category ORDER BY n DESC"
        ).fetchall()
        return [dict(r) for r in rows], ["tickets.category"]

    def _facts_unresolved(self) -> tuple[list[dict], list[str]]:
        rows = self.conn.execute(
            """SELECT id, title, priority, status, created_at FROM tickets
               WHERE status IN ('new','triaged','in_progress','pending_approval')
               ORDER BY CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
                        created_at LIMIT 25"""
        ).fetchall()
        facts = [dict(r) for r in rows]
        return facts, [r["id"] for r in facts]

    def _facts_urgent(self) -> tuple[list[dict], list[str]]:
        rows = self.conn.execute(
            """SELECT id, title, priority, status, assigned_team FROM tickets
               WHERE priority IN ('critical','high') AND status NOT IN ('resolved','closed','cancelled')
               ORDER BY created_at LIMIT 25"""
        ).fetchall()
        facts = [dict(r) for r in rows]
        return facts, [r["id"] for r in facts]

    def _facts_vpn_causes(self) -> tuple[list[dict], list[str]]:
        rows = self.conn.execute(
            "SELECT id, title, resolution_notes FROM tickets WHERE category = 'vpn' ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
        facts = [dict(r) for r in rows]
        return facts, [r["id"] for r in facts]

    def _facts_ticket(self, ticket_id: str | None) -> tuple[list[dict], list[str]]:
        if not ticket_id:
            return [], []
        row = self.conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if row is None:
            return [], []
        events = self.conn.execute(
            "SELECT action, detail, created_at FROM ticket_events WHERE ticket_id = ? ORDER BY id", (ticket_id,)
        ).fetchall()
        return [dict(row), *[dict(e) for e in events]], [ticket_id]

    # ---------------------------------------------------------------- answer
    def answer(self, question: str, ticket_id: str | None = None) -> AssistantAnswer:
        flags = detect_injection(question)
        if flags:
            return AssistantAnswer(
                answer="This question contains patterns that look like prompt injection "
                       f"({', '.join(flags)}). It was not processed by the AI layer. "
                       "Please rephrase a genuine operations question.",
                intent="refused_injection", facts=[], sources=[], ai_generated_text=False,
            )

        intent = detect_intent(question)
        if intent in ("summarize", "resolution_report") and not ticket_id:
            match = re.search(r"TCK-\d{5}", question.upper())
            ticket_id = match.group(0) if match else None

        facts, sources = self._gather(intent, ticket_id, question)
        answer_text = self._template(intent, facts, ticket_id)
        ai_generated = False

        # Optional LLM phrasing on top of verified facts (never replaces them).
        if self.provider is not None and self.settings.llm_provider != "mock" and facts:
            facts_text = json.dumps(facts, default=str)[:6000]
            response = complete_with_fallback(
                self.provider, ASSISTANT_SYSTEM, assistant_user_prompt(question, facts_text)
            )
            self.ai_logs.log(
                ticket_id=ticket_id, purpose="assistant", provider=response.provider, model=response.model,
                latency_ms=response.latency_ms, prompt_tokens=response.prompt_tokens,
                completion_tokens=response.completion_tokens, est_cost_usd=response.est_cost_usd,
                accepted=not response.fallback_used, fallback_used=response.fallback_used,
            )
            if not response.fallback_used and response.text.strip():
                answer_text = response.text.strip()
                ai_generated = True

        return AssistantAnswer(answer=answer_text, intent=intent, facts=facts, sources=sources,
                               ai_generated_text=ai_generated)

    def _gather(self, intent: str, ticket_id: str | None, question: str) -> tuple[list[dict], list[str]]:
        if intent == "top_categories":
            return self._facts_top_categories()
        if intent == "unresolved":
            return self._facts_unresolved()
        if intent == "urgent":
            return self._facts_urgent()
        if intent == "vpn_causes":
            return self._facts_vpn_causes()
        if intent in ("summarize", "resolution_report"):
            return self._facts_ticket(ticket_id)
        if intent == "troubleshooting":
            category = "other"
            if ticket_id:
                row = self.conn.execute("SELECT category FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
                if row:
                    category = row["category"]
            else:
                q_low = question.lower()
                for cat in TROUBLESHOOTING_KB:
                    if cat != "other" and cat.replace("_", " ") in q_low:
                        category = cat
                        break
            steps = TROUBLESHOOTING_KB.get(category, TROUBLESHOOTING_KB["other"])
            return [{"category": category, "suggested_steps": steps}], [f"kb:{category}"]
        if intent == "workflow_stats":
            from backend.services.analytics import compute_metrics

            m = compute_metrics(self.conn)
            keys = ["workflow_executions", "workflow_success_rate", "workflow_failure_rate",
                    "human_approval_rate", "ai_classification_acceptance_rate"]
            return [{k: m[k] for k in keys}], ["workflow_executions", "approvals", "ai_logs"]
        # general overview
        from backend.services.analytics import compute_metrics

        m = compute_metrics(self.conn)
        keys = ["total_tickets", "open_tickets", "resolved_tickets", "tickets_by_category", "avg_resolution_hours"]
        return [{k: m[k] for k in keys}], ["tickets"]

    def _template(self, intent: str, facts: list[dict], ticket_id: str | None) -> str:
        if not facts:
            if intent in ("summarize", "resolution_report"):
                return f"No ticket found for {ticket_id or 'the requested id'}. Provide a valid ticket ID (e.g. TCK-00001)."
            return "No matching data in the application database yet."
        if intent == "top_categories":
            lines = [f"{f['category']}: {f['n']} tickets" for f in facts]
            return "Most frequent incident categories (from the tickets table):\n" + "\n".join(lines)
        if intent == "unresolved":
            lines = [f"{f['id']} [{f['priority']}/{f['status']}] {f['title']}" for f in facts]
            return f"{len(facts)} unresolved ticket(s), most urgent first:\n" + "\n".join(lines)
        if intent == "urgent":
            lines = [f"{f['id']} [{f['priority']}] {f['title']} (team: {f['assigned_team'] or 'unassigned'})" for f in facts]
            return "Tickets requiring urgent attention:\n" + ("\n".join(lines) if lines else "none — no open high/critical tickets.")
        if intent == "vpn_causes":
            notes = [f["resolution_notes"] for f in facts if f.get("resolution_notes")]
            text = f"VPN tickets in the database: {len(facts)}. "
            if notes:
                text += "Recorded resolution notes:\n" + "\n".join(f"- {n[:200]}" for n in notes[:8])
            else:
                text += "No resolution notes recorded yet."
            text += "\nSuggestion: common VPN causes include expired MFA tokens, locked accounts, client version mismatches and gateway outages — verify against the facts above."
            return text
        if intent == "summarize":
            t = facts[0]
            events = facts[1:]
            text = (f"Ticket {t['id']}: {t['title']}\nCategory {t['category']}, priority {t['priority']}, "
                    f"status {t['status']}, team {t['assigned_team'] or 'unassigned'}.\n"
                    f"Description: {t['description'][:400]}\nHistory ({len(events)} events): "
                    + "; ".join(e["action"] for e in events[-8:]))
            return text
        if intent == "resolution_report":
            t = facts[0]
            return (f"DRAFT resolution report for {t['id']} — {t['title']}:\n"
                    f"Category: {t['category']} | Priority: {t['priority']} | Final status: {t['status']}\n"
                    f"Resolution notes: {t['resolution_notes'] or '(none recorded)'}\n"
                    "Suggestion: verify the notes with the assigned technician before publishing this report.")
        if intent == "troubleshooting":
            f = facts[0]
            return (f"Suggested troubleshooting steps for '{f['category']}' (knowledge base — suggestions, verify before acting):\n"
                    + "\n".join(f"{i+1}. {s}" for i, s in enumerate(f["suggested_steps"])))
        if intent == "workflow_stats":
            f = facts[0]
            return ("Workflow statistics (from execution history):\n"
                    f"- Executions: {f['workflow_executions']}\n"
                    f"- Success rate: {f['workflow_success_rate']}\n"
                    f"- Failure rate: {f['workflow_failure_rate']}\n"
                    f"- Human approval rate: {f['human_approval_rate']}\n"
                    f"- AI classification acceptance: {f['ai_classification_acceptance_rate']}")
        f = facts[0]
        return (f"Overview: {f['total_tickets']} tickets total, {f['open_tickets']} open, "
                f"{f['resolved_tickets']} resolved/closed. Average resolution time: "
                f"{f['avg_resolution_hours']} hours. Categories: {f['tickets_by_category']}")
