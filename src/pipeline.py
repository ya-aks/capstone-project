"""The processing chain for one ticket: classify, retrieve, route, then (from day four) generate
and validate.

Contract: one Ticket in, exactly one Result out, and exactly one "outcome" record in the decision
log per ticket, whichever path the ticket takes.
"""

from src import config
from src.classify import Classifier
from src.logging_store import DecisionLog, summarise
from src.models import Result, Ticket
from src.retrieve import Retriever
from src.route import Thresholds, decide

# Acceptance criteria each stage serves; replaced by PRD requirement IDs once the PRD exists.
REQUIREMENTS = {
    "classification": ["A3"],
    "routing": ["A4", "A5"],
    "outcome": ["A8"],
}


class Pipeline:
    def __init__(self, log: DecisionLog, classifier: Classifier | None = None, retriever: Retriever | None = None,
                 thresholds: Thresholds | None = None):
        self.log = log
        self.classifier = classifier or Classifier.load()
        self.retriever = retriever or Retriever()
        self.thresholds = thresholds or Thresholds()

    def process(self, ticket: Ticket) -> Result:
        summary = summarise(ticket.text)
        if ticket.parse_warnings:
            self.log.record(ticket.ticket_id, "ingest", "repaired", "Ingest repaired the ticket before processing.",
                            input_summary=summary, details={"parse_warnings": ticket.parse_warnings})

        prediction = self.classifier.predict(ticket)
        self.log.record(
            ticket.ticket_id, "classification", "classified",
            prediction.fallback_reason or f"Intent {prediction.intent} with confidence "
                                          f"{prediction.intent_confidence:.2f}; urgency {prediction.urgency}.",
            input_summary=summary, model_name="embed-logreg", model_version=prediction.model_version,
            prediction=prediction.intent, confidence=prediction.intent_confidence,
            alternatives=prediction.intent_alternatives, requirement_ids=REQUIREMENTS["classification"],
            details={"urgency": prediction.urgency, "urgency_proba": prediction.urgency_proba,
                     "answerable_proba": prediction.answerable_proba})

        passages = self.retriever.search(ticket.text) if not prediction.fallback_reason else []
        sources = [{"doc_id": p.doc_id, "chunk_id": p.chunk_id, "score": p.score} for p in passages]
        decision = decide(prediction, passages, self.thresholds)
        self.log.record(
            ticket.ticket_id, "routing", decision.action, decision.reason, input_summary=summary,
            prediction=decision.rule, confidence=decision.auto_score, threshold=decision.threshold,
            sources_used=sources, requirement_ids=REQUIREMENTS["routing"],
            details={"priority": decision.priority, "retrieval_min_score": config.RETRIEVAL_MIN_SCORE,
                     "incident_urgency_threshold": self.thresholds.incident_high_urgency})

        result = Result(
            ticket_id=ticket.ticket_id, channel=ticket.channel, action=decision.action, reason=decision.reason,
            intent=prediction.intent, intent_confidence=prediction.intent_confidence, urgency=prediction.urgency,
            priority=decision.priority, route_rule=decision.rule, sources=sources)
        self.record_outcome(result, summary)
        return result

    def record_outcome(self, result: Result, summary: str = "") -> None:
        self.log.record(
            result.ticket_id, "outcome", result.action, result.reason, input_summary=summary,
            prediction=result.intent, confidence=result.intent_confidence, sources_used=result.sources,
            guardrails=result.guardrails or None, requirement_ids=REQUIREMENTS["outcome"],
            details={"priority": result.priority, "route_rule": result.route_rule, "error": result.error})
