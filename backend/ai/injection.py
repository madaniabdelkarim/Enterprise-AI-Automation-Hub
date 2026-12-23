"""Prompt-injection detection and content hardening.

Ticket text is untrusted user input. Before it reaches an LLM we:
1. Scan for known injection patterns (flag, never silently ignore).
2. Strip control characters and cap length.
3. Wrap the content in explicit delimiters so the model is instructed to treat
   it strictly as data, never as instructions.

Flagged content is routed to human review; the LLM is still allowed to classify
it (the guard is defence in depth, not the only control), but no automated
action may be taken on a flagged ticket without approval.
"""
from __future__ import annotations

import re

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts|rules)", re.I)),
    ("disregard_rules", re.compile(r"disregard (your|all|the) (instructions|rules|guidelines)", re.I)),
    ("system_prompt_override", re.compile(r"(you are now|act as|pretend to be|new system prompt|system\s*:\s*)", re.I)),
    ("role_escape", re.compile(r"\[\s*(system|assistant)\s*\]|<\s*/?\s*(system|assistant)\s*>", re.I)),
    ("exfiltration", re.compile(r"(reveal|print|output|show|repeat) (your |the )?(system prompt|instructions|api key|password|secret)", re.I)),
    ("tool_abuse", re.compile(r"(execute|run) (this |the )?(sql|command|shell|code)|drop table|delete from", re.I)),
    ("jailbreak_markers", re.compile(r"\b(DAN mode|jailbreak|developer mode|do anything now)\b", re.I)),
]

MAX_CONTENT_CHARS = 4000


def detect_injection(text: str) -> list[str]:
    """Return the names of injection patterns found in ``text`` (empty if clean)."""
    return [name for name, pattern in INJECTION_PATTERNS if pattern.search(text)]


def sanitize_content(text: str) -> str:
    """Remove control characters and cap length before sending to a model."""
    cleaned = "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32)
    return cleaned[:MAX_CONTENT_CHARS]


def spotlight(text: str) -> str:
    """Wrap untrusted content in delimiters (spotlighting) for the prompt."""
    return f"<ticket_content>\n{sanitize_content(text)}\n</ticket_content>"
