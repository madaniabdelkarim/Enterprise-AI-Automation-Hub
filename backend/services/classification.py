"""Hybrid ticket classification: deterministic rules → LLM → validation → human review.

Confidence values are HEURISTIC scores, not statistically calibrated
probabilities. The pipeline never lets the AI silently make an important
decision: low-confidence or injection-flagged results are marked
``needs_human_review`` and the workflow engine pauses for approval.
"""
from __future__ import annotations

import logging

from backend.ai.injection import detect_injection
from backend.ai.prompts import CLASSIFICATION_SYSTEM, classification_user_prompt
from backend.ai.provider import LLMProvider, MockProvider, complete_with_fallback
from backend.ai.validation import AIValidationError, validate_classification
from backend.config import Settings
from backend.models import TEAM_FOR_CATEGORY, Category, ClassificationResult, Priority
from backend.repositories.audit import AILogRepository

logger = logging.getLogger(__name__)

# Deterministic rule base. Each category lists strong and weak indicators.
RULE_KEYWORDS: dict[str, dict[str, list[str]]] = {
    "suspicious_email": {
        "strong": ["phishing", "suspicious email", "suspicious link", "malicious attachment", "scam email"],
        "weak": ["spam", "strange email", "unexpected email", "sender unknown"],
    },
    "vpn": {
        "strong": ["vpn", "virtual private network"],
        "weak": ["remote access", "tunnel", "globalprotect", "anyconnect"],
    },
    "password_reset": {
        "strong": ["password reset", "reset my password", "reset password", "forgot password", "expired password"],
        "weak": ["password", "credentials expired"],
    },
    "account_access": {
        "strong": ["account locked", "locked out", "cannot access my account", "access denied", "account disabled"],
        "weak": ["permission", "login fails", "cannot log in", "sign in", "access request"],
    },
    "software_install": {
        "strong": ["software installation", "install software", "software request", "install request"],
        "weak": ["install", "licence", "license", "application setup"],
    },
    "hardware": {
        "strong": ["broken laptop", "hardware failure", "broken screen", "faulty keyboard", "dead battery"],
        "weak": ["laptop", "monitor", "keyboard", "mouse", "printer", "headset", "docking station"],
    },
    "network": {
        "strong": ["network outage", "no internet", "wifi down", "network connectivity"],
        "weak": ["network", "wifi", "wi-fi", "internet", "ethernet", "slow connection", "latency"],
    },
}

CRITICAL_MARKERS = ["ransomware", "data breach", "company-wide outage", "all users down", "active attack", "malware spreading"]
HIGH_MARKERS = ["urgent", "critical", "security", "phishing", "cannot work", "blocked", "asap", "immediately"]
LOW_MARKERS = ["when possible", "no rush", "low priority", "next week", "cosmetic"]


def rule_classify(title: str, description: str) -> ClassificationResult:
    """Deterministic keyword classification with a heuristic confidence score."""
    text = f"{title} {description}".lower()
    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}
    for category, groups in RULE_KEYWORDS.items():
        strong = [kw for kw in groups["strong"] if kw in text]
        weak = [kw for kw in groups["weak"] if kw in text]
        score = 2.0 * len(strong) + 0.7 * len(weak)
        if score > 0:
            scores[category] = score
            matched[category] = (strong + weak)[:6]

    if not scores:
        # No category indicators, but security escalation markers still apply.
        if any(m in text for m in CRITICAL_MARKERS):
            return ClassificationResult(
                category=Category.suspicious_email, priority=Priority.critical, suggested_team="security",
                keywords=[m for m in CRITICAL_MARKERS if m in text][:6], confidence=0.60,
                source="rules", needs_human_review=True,
                explanation="Critical security markers detected without a clear category; security team engaged, human review required.",
            )
        return ClassificationResult(
            category=Category.other, priority=Priority.medium, suggested_team=TEAM_FOR_CATEGORY["other"],
            keywords=[], confidence=0.30, source="rules", needs_human_review=True,
            explanation="No rule indicators matched; manual triage required.",
        )

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_cat, best_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0.0
    # Heuristic confidence: strong evidence + margin over the runner-up.
    margin = (best_score - runner_up) / best_score
    confidence = min(0.95, 0.45 + 0.12 * best_score + 0.25 * margin)

    if any(m in text for m in CRITICAL_MARKERS):
        priority = Priority.critical
    elif best_cat == "suspicious_email" or any(m in text for m in HIGH_MARKERS):
        priority = Priority.high
    elif any(m in text for m in LOW_MARKERS):
        priority = Priority.low
    else:
        priority = Priority.medium

    return ClassificationResult(
        category=Category(best_cat), priority=priority, suggested_team=TEAM_FOR_CATEGORY[best_cat],
        keywords=matched[best_cat], confidence=round(confidence, 2), source="rules",
        explanation=f"Deterministic rules matched '{best_cat}' (score {best_score:.1f}, margin {margin:.2f}). "
                    "Confidence is a heuristic indicator, not a calibrated probability.",
    )


class ClassificationService:
    def __init__(self, settings: Settings, provider: LLMProvider | None = None,
                 ai_logs: AILogRepository | None = None) -> None:
        self.settings = settings
        self.provider = provider or MockProvider()
        self.ai_logs = ai_logs

    def classify(self, title: str, description: str, ticket_id: str | None = None) -> ClassificationResult:
        injection_flags = detect_injection(f"{title}\n{description}")
        rules = rule_classify(title, description)

        if injection_flags:
            rules.needs_human_review = True
            rules.injection_flagged = True
            rules.explanation += f" Prompt-injection patterns detected: {', '.join(injection_flags)}. Human review mandatory."
            logger.warning("Injection patterns in ticket %s: %s", ticket_id, injection_flags)
            self._log(ticket_id, "rules", "deterministic-rules", rules, accepted=True)
            return rules

        if rules.confidence >= self.settings.rule_confidence_threshold:
            self._log(ticket_id, "rules", "deterministic-rules", rules, accepted=True)
            return rules

        # Ambiguous case → ask the LLM, validate strictly, bounded retries.
        last_error = ""
        for attempt in range(self.settings.llm_max_retries + 1):
            response = complete_with_fallback(
                self.provider, CLASSIFICATION_SYSTEM,
                classification_user_prompt(title, description), json_mode=True,
            )
            try:
                result = validate_classification(response.text, source="llm")
            except AIValidationError as exc:
                last_error = str(exc)[:300]
                logger.warning("LLM classification validation failed (attempt %d): %s", attempt + 1, last_error)
                self._log(ticket_id, response.provider, response.model, None,
                          accepted=False, response=response, validation_error=last_error)
                continue

            result.injection_flagged = False
            if response.fallback_used:
                result.source = "fallback"
                result.needs_human_review = True
                result.explanation += " (LLM unavailable; deterministic fallback used.)"
            elif result.confidence < self.settings.llm_confidence_threshold:
                result.needs_human_review = True
                result.explanation += " Confidence below threshold; human review required."
            self._log(ticket_id, response.provider, response.model, result,
                      accepted=not result.needs_human_review, response=response)
            return result

        # All LLM attempts invalid → deterministic fallback + mandatory review.
        rules.source = "fallback"
        rules.needs_human_review = True
        rules.explanation += f" LLM output failed validation ({last_error}); rule-based fallback applied, human review required."
        self._log(ticket_id, self.provider.name, getattr(self.provider, "model", "n/a"), rules,
                  accepted=False, validation_error=last_error)
        return rules

    def _log(self, ticket_id: str | None, provider: str, model: str, result: ClassificationResult | None,
             *, accepted: bool, response=None, validation_error: str = "") -> None:
        if self.ai_logs is None:
            return
        self.ai_logs.log(
            ticket_id=ticket_id, purpose="classification", provider=provider, model=model,
            latency_ms=response.latency_ms if response else 0,
            prompt_tokens=response.prompt_tokens if response else 0,
            completion_tokens=response.completion_tokens if response else 0,
            est_cost_usd=response.est_cost_usd if response else 0.0,
            confidence=result.confidence if result else None,
            accepted=accepted,
            fallback_used=bool(response.fallback_used) if response else False,
            validation_error=validation_error,
        )
