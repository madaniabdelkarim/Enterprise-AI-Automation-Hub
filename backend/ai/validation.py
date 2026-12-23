"""Strict validation of structured LLM output.

The LLM must return JSON matching ``ClassificationResult``. Anything else is
rejected: wrong types, unknown categories/teams, out-of-range confidence,
oversized fields. Validation failures trigger a bounded retry, then a
deterministic fallback with mandatory human review.
"""
from __future__ import annotations

import json
import re

from pydantic import ValidationError

from backend.models import TEAMS, ClassificationResult


class AIValidationError(ValueError):
    """Raised when model output cannot be trusted as structured data."""


def extract_json(text: str) -> dict:
    """Parse a JSON object from model output, tolerating markdown fences."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise AIValidationError("No JSON object found in model output")
        text = text[start:end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AIValidationError(f"Invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise AIValidationError("Model output must be a JSON object")
    return data


def validate_classification(text: str, *, source: str = "llm") -> ClassificationResult:
    """Validate raw model output into a ClassificationResult or raise."""
    data = extract_json(text)
    data["source"] = source
    team = data.get("suggested_team")
    if team not in TEAMS:
        raise AIValidationError(f"Unknown suggested_team: {team!r}")
    keywords = data.get("keywords", [])
    if not isinstance(keywords, list) or any(not isinstance(k, str) or len(k) > 60 for k in keywords):
        raise AIValidationError("keywords must be a list of short strings")
    try:
        return ClassificationResult.model_validate(data)
    except ValidationError as exc:
        raise AIValidationError(str(exc)) from exc
