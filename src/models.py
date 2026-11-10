"""Internal representations shared by every pipeline stage."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Channel = Literal["email", "chat", "docs_comment", "forum", "unknown"]
# draft_for_review: passed every check but, in review mode, waits for an agent to approve it (D-11)
Action = Literal["auto_respond", "draft_for_review", "escalate", "block"]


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
    reply: Optional[str] = Field(None, description="The message sent to the customer, only when auto_respond")
    delivery_mode: Optional[str] = Field(None, description="send or review: the fate of an answer that passes")
    cited_doc_ids: list[str] = Field(default_factory=list)
    generation_status: Optional[str] = None
    model: Optional[str] = None
    prompt_version: Optional[str] = None
    cached: bool = False
    escalation: Optional[dict[str, Any]] = Field(None, description="The packet a person receives")
    guardrails: dict[str, str] = Field(default_factory=dict)
    error: Optional[str] = None
    latency_ms: float = 0.0
