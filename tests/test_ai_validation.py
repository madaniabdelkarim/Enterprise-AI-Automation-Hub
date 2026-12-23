"""Strict validation of structured AI output."""
from __future__ import annotations

import json

import pytest

from backend.ai.validation import AIValidationError, extract_json, validate_classification

VALID = {
    "category": "vpn", "priority": "high", "suggested_team": "infrastructure",
    "keywords": ["vpn", "timeout"], "confidence": 0.82, "explanation": "VPN indicators present.",
}


def test_valid_output_accepted():
    result = validate_classification(json.dumps(VALID))
    assert result.category.value == "vpn"
    assert result.source == "llm"
    assert result.confidence == 0.82


def test_markdown_fenced_json_accepted():
    text = "Here you go:\n```json\n" + json.dumps(VALID) + "\n```"
    assert validate_classification(text).category.value == "vpn"


def test_invalid_json_rejected():
    with pytest.raises(AIValidationError):
        validate_classification("this is not json at all")
    with pytest.raises(AIValidationError):
        validate_classification("{broken json}")


def test_unknown_category_rejected():
    bad = {**VALID, "category": "teleportation"}
    with pytest.raises(AIValidationError):
        validate_classification(json.dumps(bad))


def test_unknown_team_rejected():
    bad = {**VALID, "suggested_team": "hackers"}
    with pytest.raises(AIValidationError):
        validate_classification(json.dumps(bad))


def test_confidence_out_of_range_rejected():
    for value in (-0.1, 1.5, "high"):
        with pytest.raises(AIValidationError):
            validate_classification(json.dumps({**VALID, "confidence": value}))


def test_bad_keywords_rejected():
    with pytest.raises(AIValidationError):
        validate_classification(json.dumps({**VALID, "keywords": "vpn"}))
    with pytest.raises(AIValidationError):
        validate_classification(json.dumps({**VALID, "keywords": [1, 2]}))


def test_non_object_rejected():
    with pytest.raises(AIValidationError):
        extract_json("[1, 2, 3]")
