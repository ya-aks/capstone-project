"""Prometheus metrics for live monitoring (Setup Guide section 06).

The dashboard needs throughput by channel and outcome, auto-answer against escalation share,
latency percentiles, guardrail activations and the confidence distribution, where drift shows
first. Metrics are recorded once per ticket, from Pipeline.handle.
"""

from prometheus_client import Counter, Gauge, Histogram

from src.models import Result

TICKETS = Counter("tickets_processed_total", "Tickets processed", ["channel", "outcome"])
ROUTE = Counter("route_decisions_total", "Routing decisions by the rule that decided them", ["rule"])
GENERATION = Counter("generation_total", "Generation attempts by status", ["status"])
GUARDRAIL_BLOCKS = Counter("guardrail_blocks_total", "Responses blocked, by guardrail", ["guardrail"])
ESCALATIONS = Counter("escalations_total", "Escalations by priority", ["priority"])
ERRORS = Counter("pipeline_errors_total", "Tickets where the pipeline raised and the harness escalated")
LATENCY = Histogram("response_seconds", "End-to-end processing time per ticket",
                    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 10, 30))
CONFIDENCE = Histogram("intent_confidence", "Calibrated intent confidence per ticket",
                       buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0))
KILL_SWITCH = Gauge("auto_respond_disabled", "1 while the kill switch is stopping automatic answers")


def observe(result: Result, seconds: float, kill_switch_on: bool) -> None:
    TICKETS.labels(channel=result.channel, outcome=result.action).inc()
    LATENCY.observe(seconds)
    KILL_SWITCH.set(1 if kill_switch_on else 0)
    if result.route_rule:
        ROUTE.labels(rule=result.route_rule).inc()
    if result.intent_confidence is not None:
        CONFIDENCE.observe(result.intent_confidence)
    if result.generation_status:
        GENERATION.labels(status=result.generation_status).inc()
    for name, outcome in result.guardrails.items():
        if outcome.startswith("fail"):
            GUARDRAIL_BLOCKS.labels(guardrail=name).inc()
    if result.action in ("escalate", "block"):  # a draft_for_review is counted under TICKETS, not here
        ESCALATIONS.labels(priority=result.priority or "unknown").inc()
    if result.error:
        ERRORS.inc()
