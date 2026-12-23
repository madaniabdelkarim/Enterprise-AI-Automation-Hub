"""Pydantic domain models and API schemas.

Enums constrain every categorical value at the API boundary; the workflow
engine and classification service reuse the same constants.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Role(str, Enum):
    admin = "admin"
    technician = "technician"
    requester = "requester"


class Category(str, Enum):
    account_access = "account_access"
    password_reset = "password_reset"
    vpn = "vpn"
    network = "network"
    software_install = "software_install"
    hardware = "hardware"
    suspicious_email = "suspicious_email"
    other = "other"


class Priority(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class TicketStatus(str, Enum):
    new = "new"
    triaged = "triaged"
    in_progress = "in_progress"
    pending_approval = "pending_approval"
    resolved = "resolved"
    closed = "closed"
    cancelled = "cancelled"


# Allowed status transitions (deterministic, enforced server-side).
STATUS_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.new: {TicketStatus.triaged, TicketStatus.cancelled},
    TicketStatus.triaged: {TicketStatus.in_progress, TicketStatus.pending_approval, TicketStatus.cancelled},
    TicketStatus.in_progress: {TicketStatus.pending_approval, TicketStatus.resolved, TicketStatus.cancelled},
    TicketStatus.pending_approval: {TicketStatus.in_progress, TicketStatus.resolved, TicketStatus.cancelled},
    TicketStatus.resolved: {TicketStatus.closed, TicketStatus.in_progress},
    TicketStatus.closed: set(),
    TicketStatus.cancelled: set(),
}

TEAM_FOR_CATEGORY: dict[str, str] = {
    "account_access": "access_management",
    "password_reset": "service_desk",
    "vpn": "infrastructure",
    "network": "infrastructure",
    "software_install": "endpoint_support",
    "hardware": "endpoint_support",
    "suspicious_email": "security",
    "other": "service_desk",
}

TEAMS = ["service_desk", "infrastructure", "security", "endpoint_support", "access_management"]


class TicketCreate(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    requester_id: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    category: Category | None = None
    priority: Priority | None = None

    @field_validator("title", "description")
    @classmethod
    def strip_control_chars(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v if ch == "\n" or ch == "\t" or ord(ch) >= 32)
        return cleaned.strip()


class TicketUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=5, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    category: Category | None = None
    priority: Priority | None = None
    assigned_team: str | None = None
    resolution_notes: str | None = Field(default=None, max_length=5000)


class TicketOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    assigned_team: str | None
    requester_id: str
    resolution_notes: str
    source: str


class StatusChange(BaseModel):
    status: TicketStatus
    note: str = Field(default="", max_length=1000)


class AssignRequest(BaseModel):
    team: str
    note: str = Field(default="", max_length=500)


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=6, max_length=128)


class UserOut(BaseModel):
    id: str
    username: str
    display_name: str
    role: Role
    team: str
    is_active: bool


class ClassificationResult(BaseModel):
    """Strict schema for AI classification output (rules or LLM)."""

    category: Category
    priority: Priority
    suggested_team: str
    keywords: list[str] = Field(default_factory=list, max_length=12)
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str = Field(default="", max_length=1000)
    needs_human_review: bool = False
    source: str = "rules"  # rules | llm | fallback
    injection_flagged: bool = False


class AssistantQuery(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    ticket_id: str | None = None


class AssistantAnswer(BaseModel):
    answer: str
    intent: str
    facts: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    ai_generated_text: bool = False
    disclosure: str = (
        "Facts come from the application database. Any phrasing produced by an LLM is a suggestion, "
        "not a verified fact. Verify before acting."
    )


class ApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str = Field(default="", max_length=1000)


class WorkflowStartRequest(BaseModel):
    workflow_key: str
    ticket_id: str
    idempotency_key: str | None = None


class IntegrationTestRequest(BaseModel):
    channel: str
    message: str = Field(default="Integration test from Enterprise AI Automation Hub", max_length=500)
