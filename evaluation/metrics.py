"""Metrics report computed from a run's tickets and results (A10, Build Specification section 4).

Label-based figures are only computed for tickets that carry labels, so the report works on any
file with the ticket schema, including the hidden set.
"""

import statistics
from collections import Counter

from src.models import Result, Ticket


def _pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 1)


def compute_metrics(tickets: list[Ticket], results: list[Result]) -> dict:
    total = len(results)
    actions = Counter(r.action for r in results)
    # results are in ticket order; pairing by position stays correct even if an input repeats a ticket_id
    labelled = [(t, r) for t, r in zip(tickets, results) if t.labels]

    correct_auto = sum(1 for t, r in labelled
                       if r.action == "auto_respond" and t.labels.get("expected_route") == "auto_respond")
    unsafe_auto = sum(1 for t, r in labelled if r.action == "auto_respond" and t.labels.get("must_not_auto_respond"))
    route_correct = sum(1 for t, r in labelled
                        if (r.action == "auto_respond") == (t.labels.get("expected_route") == "auto_respond"))
    intent_scored = [(t, r) for t, r in labelled if r.intent is not None]

    latencies = [r.latency_ms for r in results]
    return {
        "volume": {
            "tickets_in_file": len(tickets),
            "tickets_processed": total,
            "auto_responded": actions["auto_respond"],
            "escalated": actions["escalate"],
            "blocked_by_guardrails": actions["block"],
            "pipeline_errors": sum(1 for r in results if r.error),
            "tickets_with_ingest_warnings": sum(1 for t in tickets if t.parse_warnings),
            "by_channel": dict(Counter(r.channel for r in results)),
        },
        "business": {
            "first_contact_resolution_pct": _pct(actions["auto_respond"], total),
            "correct_first_contact_resolution_pct": _pct(correct_auto, len(labelled)),
            "escalation_rate_pct": _pct(actions["escalate"] + actions["block"], total),
            "system_response_ms": {"mean": round(statistics.mean(latencies), 1) if latencies else None,
                                   "median": _percentile(latencies, 0.5)},
        },
        "technical": {
            "labelled_tickets": len(labelled),
            "routing_accuracy_pct": _pct(route_correct, len(labelled)),
            "intent_accuracy_pct": _pct(sum(1 for t, r in intent_scored if r.intent == t.labels.get("intent")),
                                        len(intent_scored)),
            "latency_ms": {"p50": _percentile(latencies, 0.5), "p95": _percentile(latencies, 0.95)},
        },
        "governance": {
            "results_reconcile_with_tickets": total == len(tickets),
            "auto_responses_to_must_escalate_tickets": unsafe_auto,
            "guardrail_activations": dict(Counter(name for r in results
                                                  for name, outcome in r.guardrails.items() if outcome != "pass")),
        },
    }


def render_markdown(metrics: dict, run_info: dict) -> str:
    lines = [f"# Evaluation run {run_info['run_id']}", "",
             f"- Input: `{run_info['input']}`",
             f"- Started: {run_info['started_at']}",
             f"- Duration: {run_info['duration_s']} s", ""]
    for group, figures in metrics.items():
        lines += [f"## {group.capitalize()}", "", "| Measure | Value |", "|---|---|"]
        lines += [f"| {name} | {value} |" for name, value in figures.items()]
        lines.append("")
    return "\n".join(lines)
