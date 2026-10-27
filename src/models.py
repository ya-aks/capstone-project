"""Internal representations shared by every pipeline stage."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Channel = Literal["email", "chat", "docs_comment", "forum", "unknown"]
Action = Literal["auto_respond", "escalate", "block"]


class Ticket(BaseModel):
    """One ticket after ingest, identical in shape whatever channel it arrived on."""

    ticket_id: str
    channel: Channel
    subject: str = ""
    body: str = ""
    text: str = Field("", description="Cleaned subject and body, the input to classification and retrieval")
    received_at: Optional[datetime] = None
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    customer_tier: Optional[str] = None
    customer_region: Optional[str] = None
    language_fluency: Optional[str] = None
    labels: Optional[dict[str, Any]] = None
    history: Optional[dict[str, Any]] = None
    original: Any = Field(None, description="The record exactly as received, kept for audit")
    parse_warnings: list[str] = Field(default_factory=list)


class Result(BaseModel):
    """The terminal outcome for one ticket. Every ingested ticket produces exactly one."""

    ticket_id: str
    channel: Channel
    action: Action
    reason: str
    intent: Optional[str] = None
    intent_confidence: Optional[float] = None
    urgency: Optional[str] = None
    priority: Optional[str] = Field(None, description="P1-P3, the order a person should pick escalations up in")
    route_rule: Optional[str] = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    draft: Optional[str] = None
    guardrails: dict[str, str] = Field(default_factory=dict)
    error: Optional[str] = None
    latency_ms: float = 0.0
