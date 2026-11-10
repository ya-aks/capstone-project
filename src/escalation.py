"""The context a person receives with an escalated ticket.

From the tier-two interview: "here is the ticket, here is what I think it is about, here is the
documentation that seemed relevant, and here is specifically what I was not confident about".
Built without a model call, so every escalation gets a packet even during a provider outage.

In review mode (D-11) an answer that passed every check gets the same packet, so the agent who
approves it sees the draft, the pages it cites and the summary: "a draft and the relevant page
attached", as the tier-one agent asked.
"""

import re

from src.classify import Prediction
from src.generate import Generation
from src.guardrails import GuardrailReport
from src.models import Ticket
from src.retrieve import Passage
from src.route import RouteDecision


def _extract_summary(ticket: Ticket, limit: int = 200) -> str:
    first = re.split(r"(?<=[.!?])\s+", ticket.body or ticket.text, maxsplit=1)[0]
    summary = f"{ticket.subject}: {first}" if ticket.subject else first
    return summary if len(summary) <= limit else summary[: limit - 1] + "…"


def unsure_about(prediction: Prediction, generation: Generation | None, report: GuardrailReport | None) -> list[str]:
    notes = []
    if prediction.fallback_reason:
        notes.append(f"Could not classify the ticket: {prediction.fallback_reason}.")
    elif prediction.intent_confidence < 0.95:
        options = ", ".join(f"{a['value']} ({a['confidence']:.2f})" for a in prediction.intent_alternatives)
        notes.append(f"Intent is {prediction.intent} at {prediction.intent_confidence:.2f}; it may be {options}.")
    if prediction.urgency_confidence < 0.6 and not prediction.fallback_reason:
        spread = ", ".join(f"{k} {v:.2f}" for k, v in sorted(prediction.urgency_proba.items(), key=lambda kv: -kv[1]))
        notes.append(f"Urgency is uncertain ({spread}); check the customer's impact.")
    if generation and generation.answer.unknowns:
        notes += [f"The documentation does not cover: {u}" for u in generation.answer.unknowns]
    if generation and generation.status in ("unavailable", "invalid_output"):
        notes.append(f"No draft could be produced ({generation.error}).")
    if report:
        notes += [f"Guardrail {c.name} blocked the draft: {c.detail}." for c in report.failures]
    return notes


def build_packet(ticket: Ticket, prediction: Prediction, decision: RouteDecision, passages: list[Passage],
                 reason: str, generation: Generation | None = None, report: GuardrailReport | None = None,
                 for_review: bool = False) -> dict:
    draft = None
    if generation and generation.reply:
        if report and report.blocked:
            status = "blocked by guardrails; do not send as is"
        elif for_review:
            status = ("awaiting agent approval; passed every guardrail. Check it against the cited pages, then "
                      "send or edit it. Its closing line tells the customer an agent checked it.")
        else:
            status = "unsent draft"
        draft = {"text": generation.reply, "status": status}
    return {
        "summary": generation.answer.summary if generation and generation.answer.summary else _extract_summary(ticket),
        "priority": decision.priority,
        "why_escalated": reason,
        "needs_agent_approval": for_review,
        "channel": ticket.channel,
        "customer": {"customer_id": ticket.customer_id, "tier": ticket.customer_tier,
                     "region": ticket.customer_region, "language_fluency": ticket.language_fluency},
        "predicted_intent": {"value": prediction.intent, "confidence": prediction.intent_confidence},
        "alternatives": prediction.intent_alternatives,
        "urgency": {"predicted": prediction.urgency, "probabilities": prediction.urgency_proba},
        "unsure_about": unsure_about(prediction, generation, report),
        "relevant_documentation": [{"doc_id": p.doc_id, "title": p.title, "score": p.score} for p in passages],
        "draft_reply": draft,
        "original_message": ticket.body or ticket.text,
    }
