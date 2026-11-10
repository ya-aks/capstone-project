"""The processing chain for one ticket: classify, retrieve, route, generate, validate.

Contract: one Ticket in, exactly one Result out, and exactly one "outcome" record in the decision
log per ticket, whichever path the ticket takes. Every ticket that does not end in a sent answer
carries an escalation packet.

The delivery mode (D-11) only changes the last step. In "send" mode an answer that passes every
guardrail goes to the customer. In "review" mode, or for a customer tier listed in REVIEW_TIERS,
it ends as draft_for_review instead: nothing is sent, and the packet carries the draft for an
agent to approve.
"""

import json
import time

from src import config, monitoring
from src.classify import Classifier, Prediction
from src.escalation import build_packet
from src.generate import Generation, generate
from src.guardrails import GuardrailReport, scan_ticket, validate
from src.llm import LLMClient, default_client
from src.logging_store import DecisionLog, summarise
from src.models import Result, Ticket
from src.retrieve import Retriever, retrieval_query
from src.route import Thresholds, auto_respond_enabled, decide

# Acceptance criteria each stage serves; replaced by PRD requirement IDs once the PRD exists.
REQUIREMENTS = {
    "classification": ["A3"],
    "routing": ["A4", "A5"],
    "generation": ["A6", "A11"],
    "validation": ["A7"],
    "outcome": ["A8"],
}

GENERATION_ESCALATIONS = {
    "cannot_answer": "Escalated: the documentation does not fully answer this ticket.",
    "unavailable": "Escalated: the answer service is unavailable, so a person should reply.",
    "invalid_output": "Escalated: the drafted answer could not be read, so a person should reply.",
}


def known_customer_names() -> set[str]:
    """Names the private-data guardrail must never let into a reply."""
    names = set()
    for name in ("development_tickets.json", "validation_tickets.json"):
        path = config.DATA_DIR / name
        if path.exists():
            names |= {t.get("customer_name") for t in json.loads(path.read_text(encoding="utf-8"))
                      if isinstance(t, dict) and t.get("customer_name")}
    return names


class Pipeline:
    def __init__(self, log: DecisionLog, classifier: Classifier | None = None, retriever: Retriever | None = None,
                 llm: LLMClient | None = None, thresholds: Thresholds | None = None, mode: str | None = None,
                 review_tiers: set[str] | frozenset[str] | None = None):
        self.log = log
        self.classifier = classifier or Classifier.load()
        self.retriever = retriever or Retriever()
        self.llm = llm or default_client()
        self.thresholds = thresholds or Thresholds()
        self.customer_names = known_customer_names()
        self.mode = mode or config.AUTO_RESPOND_MODE
        if self.mode not in config.DELIVERY_MODES:
            raise ValueError(f"unknown delivery mode {self.mode!r}; expected one of {config.DELIVERY_MODES}")
        self.review_tiers = frozenset(t.lower() for t in (config.REVIEW_TIERS if review_tiers is None
                                                          else review_tiers))

    def delivery_mode(self, ticket: Ticket) -> str:
        """send or review for this ticket: review if the mode says so or the customer's tier is listed."""
        if self.mode == "review" or (ticket.customer_tier or "").lower() in self.review_tiers:
            return "review"
        return "send"

    def handle(self, ticket: Ticket) -> Result:
        """process() wrapped so that nothing escapes: an exception becomes a logged escalation.

        This is the entry point for the harness and the API. Every ticket is timed and counted
        for monitoring, whichever path it took.
        """
        started = time.perf_counter()
        try:
            result = self.process(ticket)
        except Exception as exc:  # isolate each ticket so one failure cannot stop a run
            result = Result(ticket_id=ticket.ticket_id, channel=ticket.channel, action="escalate", priority="P1",
                            reason="Escalated: the pipeline failed on this ticket, so a person should handle it.",
                            error=f"{type(exc).__name__}: {exc}", delivery_mode=self.delivery_mode(ticket))
            result.escalation = {"summary": summarise(ticket.text), "priority": "P1", "why_escalated": result.reason,
                                 "unsure_about": [f"Processing failed: {result.error}"],
                                 "original_message": ticket.body or ticket.text}
            try:
                self.record_outcome(result, summarise(ticket.text))
            except Exception as log_exc:  # the run continues; the reconciliation figure will show the gap
                result.error += f"; decision log write failed: {type(log_exc).__name__}: {log_exc}"
        seconds = time.perf_counter() - started
        result.latency_ms = round(seconds * 1000, 2)
        monitoring.observe(result, seconds, not auto_respond_enabled())
        return result

    def process(self, ticket: Ticket) -> Result:
        if ticket.customer_name:
            self.customer_names.add(ticket.customer_name)
        summary = summarise(ticket.text)
        if ticket.parse_warnings:
            self.log.record(ticket.ticket_id, "ingest", "repaired", "Ingest repaired the ticket before processing.",
                            input_summary=summary, details={"parse_warnings": ticket.parse_warnings})

        mode = self.delivery_mode(ticket)
        prediction = self.classifier.predict(ticket)
        self._log_classification(ticket, prediction, summary)

        query = retrieval_query(ticket.text, prediction.intent, prediction.intent_confidence, self.thresholds.auto)
        passages = self.retriever.search(query) if not prediction.fallback_reason else []
        decision = decide(prediction, passages, self.thresholds, text=ticket.text)
        sources = [{"doc_id": p.doc_id, "chunk_id": p.chunk_id, "score": p.score} for p in passages]
        self.log.record(
            ticket.ticket_id, "routing", decision.action, decision.reason, input_summary=summary,
            prediction=decision.rule, confidence=decision.auto_score, threshold=decision.threshold,
            sources_used=sources, requirement_ids=REQUIREMENTS["routing"],
            details={"priority": decision.priority, "retrieval_min_score": config.RETRIEVAL_MIN_SCORE,
                     "incident_urgency_threshold": self.thresholds.incident_high_urgency,
                     "delivery_mode": mode})

        result = Result(ticket_id=ticket.ticket_id, channel=ticket.channel, action=decision.action,
                        reason=decision.reason, intent=prediction.intent,
                        intent_confidence=prediction.intent_confidence, urgency=prediction.urgency,
                        priority=decision.priority, route_rule=decision.rule, sources=sources,
                        delivery_mode=mode)
        generation = report = None
        if decision.action == "auto_respond" and not (scan := scan_ticket(ticket)).passed:
            report = GuardrailReport([scan])
            self.log.record(ticket.ticket_id, "validation", "block", f"Blocked before generation: {scan.detail}.",
                            input_summary=summary, guardrails=report.as_dict(),
                            requirement_ids=REQUIREMENTS["validation"])
            result.guardrails = report.as_dict()
            result.action = "block"
            result.reason = f"Blocked and escalated: {scan.name} ({scan.detail}); the ticket was not sent to the model."
        elif decision.action == "auto_respond":
            generation = generate(ticket, passages, self.llm, mode=mode)
            self._log_generation(ticket, generation, summary)
            result.generation_status, result.model = generation.status, generation.model
            result.prompt_version, result.cached = generation.prompt_version, generation.cached
            if generation.status == "ok":
                report = validate(ticket, generation, passages, decision, self.customer_names)
                self._log_validation(ticket, report, generation, summary)
                result.guardrails = report.as_dict()
                if report.blocked:
                    result.action = "block"
                    result.reason = ("Blocked and escalated: " +
                                     "; ".join(f"{c.name} ({c.detail})" for c in report.failures) + ".")
                else:
                    result.cited_doc_ids = sorted({d for s in generation.answer.answer_sentences for d in s.doc_ids})
                    if mode == "review":  # the draft goes in the packet; nothing reaches the customer yet
                        result.action = "draft_for_review"
                        result.reason = ("Drafted for review: the answer passed every guardrail, but in review mode "
                                         "a support agent must approve it before it is sent.")
                    else:
                        result.reply = generation.reply
            else:
                result.action, result.reason = "escalate", GENERATION_ESCALATIONS[generation.status]

        if result.action != "auto_respond":
            result.escalation = build_packet(ticket, prediction, decision, passages, result.reason, generation, report,
                                             for_review=result.action == "draft_for_review")
        self.record_outcome(result, summary)
        return result

    def _log_classification(self, ticket: Ticket, prediction: Prediction, summary: str) -> None:
        self.log.record(
            ticket.ticket_id, "classification", "classified",
            prediction.fallback_reason or f"Intent {prediction.intent} with confidence "
                                          f"{prediction.intent_confidence:.2f}; urgency {prediction.urgency}.",
            input_summary=summary, model_name="embed-logreg", model_version=prediction.model_version,
            prediction=prediction.intent, confidence=prediction.intent_confidence,
            alternatives=prediction.intent_alternatives, requirement_ids=REQUIREMENTS["classification"],
            details={"urgency": prediction.urgency, "urgency_proba": prediction.urgency_proba,
                     "answerable_proba": prediction.answerable_proba})

    def _log_generation(self, ticket: Ticket, generation: Generation, summary: str) -> None:
        reason = {"ok": "Drafted a cited answer from the retrieved documentation.",
                  **GENERATION_ESCALATIONS}[generation.status]
        self.log.record(
            ticket.ticket_id, "generation", generation.status, reason, input_summary=summary,
            model_name=generation.model, prompt_version=generation.prompt_version,
            requirement_ids=REQUIREMENTS["generation"],
            details={"cached": generation.cached, "latency_ms": generation.latency_ms, "error": generation.error,
                     "unknowns": generation.answer.unknowns, "summary": generation.answer.summary,
                     "injection_suspected": generation.answer.injection_suspected,
                     "sentences": [s.model_dump() for s in generation.answer.answer_sentences]})

    def _log_validation(self, ticket: Ticket, report: GuardrailReport, generation: Generation, summary: str) -> None:
        reason = ("Blocked: " + "; ".join(f"{c.name}: {c.detail}" for c in report.failures)) if report.blocked \
            else "All guardrails passed."
        self.log.record(ticket.ticket_id, "validation", "block" if report.blocked else "pass", reason,
                        input_summary=summary, guardrails=report.as_dict(), prompt_version=generation.prompt_version,
                        requirement_ids=REQUIREMENTS["validation"])

    def record_outcome(self, result: Result, summary: str = "") -> None:
        self.log.record(
            result.ticket_id, "outcome", result.action, result.reason, input_summary=summary,
            prediction=result.intent, confidence=result.intent_confidence, sources_used=result.sources,
            guardrails=result.guardrails or None, prompt_version=result.prompt_version,
            requirement_ids=REQUIREMENTS["outcome"],
            details={"priority": result.priority, "route_rule": result.route_rule, "error": result.error,
                     "generation_status": result.generation_status, "model": result.model,
                     "cited_doc_ids": result.cited_doc_ids, "delivery_mode": result.delivery_mode,
                     "requires_agent_approval": result.action == "draft_for_review",
                     "sent_to_customer": result.action == "auto_respond"})
