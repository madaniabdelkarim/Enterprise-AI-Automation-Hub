"""LLM provider abstraction and fallback tests."""
from __future__ import annotations

import json

from backend.ai.provider import (
    MockProvider,
    OpenAICompatibleProvider,
    build_provider,
    complete_with_fallback,
)
from backend.config import Settings


def test_mock_provider_deterministic_json():
    provider = MockProvider()
    a = provider.complete("sys", "Classify: VPN tunnel timeout", json_mode=True)
    b = provider.complete("sys", "Classify: VPN tunnel timeout", json_mode=True)
    assert a.text == b.text
    data = json.loads(a.text)
    assert data["category"] == "vpn"
    assert a.provider == "mock"
    assert a.est_cost_usd == 0.0


def test_mock_provider_labels_plain_text():
    result = MockProvider().complete("sys", "Summarize the incident")
    assert "mock" in result.text.lower()


def test_build_provider_defaults_to_mock():
    assert build_provider(Settings(llm_provider="mock")).name == "mock"
    assert build_provider(Settings(llm_provider="openai_compatible")).name == "openai_compatible"


def test_openai_provider_requires_key():
    provider = OpenAICompatibleProvider(Settings(llm_provider="openai_compatible", llm_api_key=""))
    try:
        provider.complete("sys", "user")
        raise AssertionError("expected RuntimeError")
    except RuntimeError as exc:
        assert "EAH_LLM_API_KEY" in str(exc)


def test_fallback_on_failure_is_flagged():
    class Broken:
        name = "broken"

        def complete(self, system, user, *, json_mode=False):
            raise TimeoutError("network down")

    result = complete_with_fallback(Broken(), "sys", "VPN problem", json_mode=True)
    assert result.fallback_used
    assert result.provider == "mock"
    assert "TimeoutError" in result.error
    json.loads(result.text)  # still valid structured output


def test_fallback_not_used_on_success():
    result = complete_with_fallback(MockProvider(), "sys", "hello")
    assert not result.fallback_used
