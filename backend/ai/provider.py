"""Provider-independent LLM integration.

Two providers ship out of the box:

- ``MockProvider``: deterministic, offline, zero-cost. It exists so the whole
  platform runs without any API key. Its outputs are clearly labelled as mock.
- ``OpenAICompatibleProvider``: any chat-completions API that follows the
  OpenAI schema (OpenAI, Azure OpenAI deployments, Ollama, Groq, OpenRouter...).

``complete_with_fallback`` never raises: on any provider failure it falls back
to the mock provider and records that a fallback happened. Latency, token
usage and an *estimated* cost are tracked for every call.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from backend.config import Settings


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    est_cost_usd: float = 0.0
    fallback_used: bool = False
    error: str = ""
    metadata: dict = field(default_factory=dict)


class LLMProvider(Protocol):
    name: str

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> LLMResponse: ...


class MockProvider:
    """Deterministic offline provider used as default and as failure fallback.

    It performs simple keyword analysis so demos remain meaningful without a
    network connection. It is NOT a real language model; every response is
    labelled ``provider='mock'``.
    """

    name = "mock"

    CATEGORY_KEYWORDS = {
        "suspicious_email": ["phishing", "suspicious email", "suspicious link", "spam", "scam"],
        "vpn": ["vpn", "virtual private network", "remote access tunnel"],
        "password_reset": ["password reset", "reset my password", "forgot password", "expired password"],
        "account_access": ["cannot access", "account locked", "locked out", "access denied", "permission"],
        "software_install": ["install", "installation", "software request", "license", "licence"],
        "hardware": ["laptop", "monitor", "keyboard", "mouse", "printer", "hardware", "screen", "battery"],
        "network": ["network", "wifi", "wi-fi", "internet", "connectivity", "ethernet", "slow connection"],
    }

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> LLMResponse:
        start = time.perf_counter()
        text = self._classify_json(user) if json_mode else self._plain_text(user)
        latency = int((time.perf_counter() - start) * 1000)
        return LLMResponse(
            text=text, provider="mock", model="deterministic-mock-v1", latency_ms=latency,
            prompt_tokens=len(user.split()), completion_tokens=len(text.split()),
            est_cost_usd=0.0, metadata={"note": "offline deterministic mock, not a real LLM"},
        )

    def _classify_json(self, user: str) -> str:
        low = user.lower()
        best, best_hits = "other", 0
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in low)
            if hits > best_hits:
                best, best_hits = category, hits
        priority = "medium"
        if best == "suspicious_email" or any(w in low for w in ("urgent", "critical", "security breach", "ransomware")):
            priority = "high"
        if any(w in low for w in ("ransomware", "data breach", "all users down", "company-wide")):
            priority = "critical"
        teams = {
            "account_access": "access_management", "password_reset": "service_desk", "vpn": "infrastructure",
            "network": "infrastructure", "software_install": "endpoint_support", "hardware": "endpoint_support",
            "suspicious_email": "security", "other": "service_desk",
        }
        keywords = [kw for kw in self.CATEGORY_KEYWORDS.get(best, []) if kw in low][:6]
        confidence = 0.55 + 0.1 * best_hits if best != "other" else 0.35
        return json.dumps({
            "category": best, "priority": priority, "suggested_team": teams[best],
            "keywords": keywords, "confidence": min(confidence, 0.9),
            "explanation": f"Mock keyword analysis matched {best_hits} indicator(s) for '{best}'. "
                           "Heuristic confidence, not a calibrated probability.",
        })

    def _plain_text(self, user: str) -> str:
        return ("[Mock provider — offline deterministic text, not a real LLM] "
                "Summary based on the provided facts: " + re.sub(r"\s+", " ", user)[:400])


class OpenAICompatibleProvider:
    """Chat-completions client for any OpenAI-compatible endpoint."""

    name = "openai_compatible"

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.llm_base_url.rstrip("/")
        self.api_key = settings.llm_api_key
        self.model = settings.llm_model
        self.timeout = settings.llm_timeout_seconds
        self.in_cost = settings.llm_input_cost_per_1k
        self.out_cost = settings.llm_output_cost_per_1k

    def complete(self, system: str, user: str, *, json_mode: bool = False) -> LLMResponse:
        if not self.api_key:
            raise RuntimeError("EAH_LLM_API_KEY is not configured")
        payload: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.1,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        start = time.perf_counter()
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=self.timeout,
        )
        latency = int((time.perf_counter() - start) * 1000)
        resp.raise_for_status()
        data = resp.json()
        text = data["choices"][0]["message"]["content"] or ""
        usage = data.get("usage", {})
        pt, ct = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
        return LLMResponse(
            text=text, provider=self.name, model=self.model, latency_ms=latency,
            prompt_tokens=pt, completion_tokens=ct,
            est_cost_usd=round(pt / 1000 * self.in_cost + ct / 1000 * self.out_cost, 6),
            metadata={"endpoint": self.base_url},
        )


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "openai_compatible":
        return OpenAICompatibleProvider(settings)
    return MockProvider()


def complete_with_fallback(
    provider: LLMProvider, system: str, user: str, *, json_mode: bool = False
) -> LLMResponse:
    """Try the configured provider; on any failure fall back to the mock.

    The fallback is always flagged so callers and audit logs can distinguish
    real model output from the deterministic offline substitute.
    """
    try:
        return provider.complete(system, user, json_mode=json_mode)
    except Exception as exc:  # noqa: BLE001 - deliberate broad catch for graceful degradation
        mock = MockProvider()
        result = mock.complete(system, user, json_mode=json_mode)
        result.fallback_used = True
        result.error = f"{type(exc).__name__}: {exc}"[:300]
        return result
