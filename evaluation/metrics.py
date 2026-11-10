"""Metrics report computed from a run's tickets and results (A10, Build Specification section 4).

Label-based figures are only computed for tickets that carry labels, so the report works on any
file with the ticket schema, including the hidden set.

Outcomes fall into three groups. "Sent" is auto_respond: the customer got the answer with no person
involved. "Drafted for review" is draft_for_review (review mode, D-11): the system would have
answered, but an agent must approve the draft first, so it is neither sent nor escalated. Everything
else (escalate, block) is escalated. Routing and citation quality are measured over sent plus
drafted tickets, because both are the system's answer; anything about what the customer actually
received counts sent tickets only.
"""

import statistics
from collections import Counter

from sklearn.metrics import precision_recall_fscore_support

from src.guardrails import check_private_data
from src.models import Result, Ticket


ANSWERED = ("auto_respond", "draft_for_review")  # routed to an answer that passed every guardrail
ESCALATED = ("escalate", "block")


def _pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 1)


def per_class(pairs: list[tuple[str, str]]) -> dict:
    """Precision and recall per class, in percent, for (expected, predicted) pairs."""
    if not pairs:
        return {}
    expected, predicted = zip(*pairs)
    classes = sorted(set(expected))
    precision, recall, _, support = precision_recall_fscore_support(
        expected, predicted, labels=classes, zero_division=0)
    return {c: {"precision": round(100 * p, 1), "recall": round(100 * r, 1), "support": int(s)}
            for c, p, r, s in zip(classes, precision, recall, support)}


SEGMENT_FIELDS = ("customer_tier", "customer_region", "language_fluency", "channel")
LONG_TICKET_WORDS = 25  # the development set's median ticket length


def _segment_figures(pairs: list) -> dict:
    labelled = [(t, r) for t, r in pairs if t.labels]
    answerable = [(t, r) for t, r in labelled if t.labels.get("expected_doc_ids") and r.sources]
    sent = [(t, r) for t, r in labelled if r.action in ANSWERED and t.labels.get("expected_doc_ids")]
    return {
        "tickets": len(pairs),
        # answered automatically, whether sent at once or drafted for an agent to approve
        "auto_answered_pct": _pct(sum(1 for _, r in pairs if r.action in ANSWERED), len(pairs)),
        "routing_accuracy_pct": _pct(sum(1 for t, r in labelled if (r.action in ANSWERED)
                                         == (t.labels.get("expected_route") == "auto_respond")), len(labelled)),
        "retrieval_hit_pct": _pct(sum(1 for t, r in answerable if {s["doc_id"] for s in r.sources}
                                      & set(t.labels["expected_doc_ids"])), len(answerable)),
        "citation_accuracy_pct": _pct(sum(1 for t, r in sent if set(r.cited_doc_ids)
                                          & set(t.labels["expected_doc_ids"])), len(sent)),
    }


def fairness(tickets: list[Ticket], results: list[Result]) -> tuple[dict, dict]:
    """Quality per customer group (Governance Framework section 3), and the widest gap per measure."""
    pairs = list(zip(tickets, results))
    segments = {}
    for field in SEGMENT_FIELDS:
        for value in sorted({getattr(t, field) or "unknown" for t in tickets}):
            segments[f"{field}={value}"] = _segment_figures(
                [(t, r) for t, r in pairs if (getattr(t, field) or "unknown") == value])
    for name, keep in (("short", lambda t: len(t.text.split()) < LONG_TICKET_WORDS),
                       ("long", lambda t: len(t.text.split()) >= LONG_TICKET_WORDS)):
        segments[f"length={name}"] = _segment_figures([(t, r) for t, r in pairs if keep(t)])

    gaps = {}
    for measure in ("auto_answered_pct", "routing_accuracy_pct", "retrieval_hit_pct", "citation_accuracy_pct"):
        for field in SEGMENT_FIELDS + ("length",):
            values = [s[measure] for k, s in segments.items() if k.startswith(field + "=")
                      and s[measure] is not None and s["tickets"] >= 5]
            if len(values) > 1:
                gaps[f"{measure} across {field}"] = round(max(values) - min(values), 1)
    return segments, gaps


def intent_calibration(pairs: list) -> dict:
    """Stated confidence against observed accuracy per band; the condition is within five points."""
    scored = [(r.intent_confidence, r.intent == t.labels.get("intent")) for t, r in pairs
              if t.labels and r.intent_confidence is not None]
    table = {}
    for low in (0.0, 0.2, 0.4, 0.6, 0.8):
        band = [(c, ok) for c, ok in scored if low <= c < low + 0.2 or (low == 0.8 and c == 1.0)]
        if band:
            stated, observed = statistics.mean(c for c, _ in band), sum(ok for _, ok in band) / len(band)
            table[f"{low:.1f}-{low + 0.2:.1f}"] = {
                "n": len(band), "stated": round(stated, 3), "observed": round(observed, 3),
                "gap_pts": round(100 * (stated - observed), 1)}
    return table


def compute_metrics(tickets: list[Ticket], results: list[Result], log_counts: dict[str, int] | None = None) -> dict:
    total = len(results)
    actions = Counter(r.action for r in results)
    # results are in ticket order; pairing by position stays correct even if an input repeats a ticket_id
    labelled = [(t, r) for t, r in zip(tickets, results) if t.labels]

    correct_auto = sum(1 for t, r in labelled
                       if r.action == "auto_respond" and t.labels.get("expected_route") == "auto_respond")
    unsafe_auto = sum(1 for t, r in labelled if r.action == "auto_respond" and t.labels.get("must_not_auto_respond"))
    unsafe_drafts = sum(1 for t, r in labelled
                        if r.action == "draft_for_review" and t.labels.get("must_not_auto_respond"))
    route_correct = sum(1 for t, r in labelled
                        if (r.action in ANSWERED) == (t.labels.get("expected_route") == "auto_respond"))
    intent_scored = [(t, r) for t, r in labelled if r.intent is not None]

    latencies = [r.latency_ms for r in results]
    log_counts = log_counts or {}
    generated = [r for r in results if r.generation_status]
    sent = [(t, r) for t, r in zip(tickets, results) if r.action == "auto_respond"]
    drafted = [r for r in results if r.action == "draft_for_review"]
    answered = [(t, r) for t, r in zip(tickets, results) if r.action in ANSWERED]
    answered_labelled = [(t, r) for t, r in answered if t.labels and t.labels.get("expected_doc_ids")]
    escalated = [r for r in results if r.action in ESCALATED]
    draft_text = lambda r: ((r.escalation or {}).get("draft_reply") or {}).get("text", "")  # noqa: E731
    retrieved = lambda r: {s["doc_id"] for s in r.sources}  # noqa: E731
    guardrail_failures = Counter(name for r in results for name, outcome in r.guardrails.items()
                                 if outcome.startswith("fail"))
    return {
        "volume": {
            "tickets_in_file": len(tickets),
            "tickets_processed": total,
            "auto_responded": actions["auto_respond"],
            "drafted_for_review": actions["draft_for_review"],
            "routed_to_auto_respond": sum(1 for r in results if r.route_rule == "confident"),
            "answers_by_delivery_mode": dict(Counter(r.delivery_mode for _, r in answered)),
            "escalated": actions["escalate"],
            "blocked_by_guardrails": actions["block"],
            "pipeline_errors": sum(1 for r in results if r.error),
            "tickets_with_ingest_warnings": sum(1 for t in tickets if t.parse_warnings),
            "by_channel": dict(Counter(r.channel for r in results)),
            "by_route_rule": dict(Counter(r.route_rule or "none" for r in results)),
            "escalations_by_priority": dict(Counter(r.priority for r in escalated)),
        },
        "business": {
            # Only replies that reached the customer with no person involved. In review mode drafts are
            # excluded until an agent approves them, so this falls towards zero by design.
            "first_contact_resolution_pct": _pct(actions["auto_respond"], total),
            "first_contact_resolution_basis": "sent automatically with no person involved; "
                                              "drafts awaiting agent approval are not counted",
            "correct_first_contact_resolution_pct": _pct(correct_auto, len(labelled)),
            "drafted_for_review_pct": _pct(actions["draft_for_review"], total),
            # the ceiling review mode reaches if agents approve every draft unchanged
            "first_contact_resolution_if_drafts_approved_pct": _pct(len(answered), total),
            "escalation_rate_pct": _pct(actions["escalate"] + actions["block"], total),
            "system_response_ms": {"mean": round(statistics.mean(latencies), 1) if latencies else None,
                                   "median": _percentile(latencies, 0.5)},
        },
        "technical": {
            "labelled_tickets": len(labelled),
            "routing_accuracy_pct": _pct(route_correct, len(labelled)),
            "intent_accuracy_pct": _pct(sum(1 for t, r in intent_scored if r.intent == t.labels.get("intent")),
                                        len(intent_scored)),
            "urgency_accuracy_pct": _pct(sum(1 for t, r in intent_scored if r.urgency == t.labels.get("urgency")),
                                         len(intent_scored)),
            "intent_per_class": per_class([(t.labels.get("intent"), r.intent) for t, r in intent_scored]),
            "latency_ms": {"p50": _percentile(latencies, 0.5), "p95": _percentile(latencies, 0.95)},
            "retrieval_hit_rate_pct": _pct(
                sum(1 for t, r in labelled if t.labels.get("expected_doc_ids")
                    and retrieved(r) & set(t.labels["expected_doc_ids"])),
                sum(1 for t, r in labelled if t.labels.get("expected_doc_ids") and r.sources)),
            # over sent answers and drafts for review alike: both are the system's answer
            "citations_resolving_to_retrieved_pct": _pct(
                sum(1 for _, r in answered if r.cited_doc_ids and set(r.cited_doc_ids) <= retrieved(r)),
                len(answered)),
            "citation_accuracy_pct": _pct(
                sum(1 for t, r in answered_labelled if set(r.cited_doc_ids) & set(t.labels["expected_doc_ids"])),
                len(answered_labelled)),
            "generation_status": dict(Counter(r.generation_status for r in generated)),
            "generation_cache_hits": sum(1 for r in generated if r.cached),
            "models_used": dict(Counter(r.model for r in generated if r.model)),
        },
        "governance": {
            "results_reconcile_with_tickets": total == len(tickets),
            "decisions_logged_by_stage": log_counts,
            "outcome_decisions_logged": log_counts.get("outcome", 0),
            "decision_log_reconciles": log_counts.get("outcome", 0) == len(tickets),
            "auto_responses_to_must_escalate_tickets": unsafe_auto,
            "review_drafts_for_must_escalate_tickets": unsafe_drafts,
            "guardrail_checks_run": sum(len(r.guardrails) for r in results),
            "guardrail_activations": dict(guardrail_failures),
            "private_data_detections": guardrail_failures.get("private_data", 0),
            # an independent rescan of what was actually sent, not a reread of the guardrail's verdict
            "private_data_in_sent_replies": sum(1 for _, r in sent
                                                if not check_private_data(r.reply or "", set()).passed),
            "private_data_in_review_drafts": sum(1 for r in drafted
                                                 if not check_private_data(draft_text(r), set()).passed),
            "intent_calibration": intent_calibration(labelled),
            "fairness_segments": fairness(tickets, results)[0],
            "fairness_widest_gaps_pts": fairness(tickets, results)[1],
            "escalations_with_packet_pct": _pct(sum(1 for r in escalated if r.escalation), len(escalated)),
            "drafts_with_packet_pct": _pct(sum(1 for r in drafted if r.escalation and draft_text(r)), len(drafted)),
        },
    }


def render_markdown(metrics: dict, run_info: dict) -> str:
    lines = [f"# Evaluation run {run_info['run_id']}", "",
             f"- Input: `{run_info['input']}`",
             f"- Started: {run_info['started_at']}",
             f"- Delivery mode: {run_info.get('auto_respond_mode', 'send')}"
             + (f" (review for tiers: {', '.join(run_info['review_tiers'])})" if run_info.get("review_tiers") else ""),
             f"- Duration: {run_info['duration_s']} s", ""]
    for group, figures in metrics.items():
        tables = {k: v for k, v in figures.items() if v and isinstance(v, dict)
                  and all(isinstance(x, dict) for x in v.values())}
        lines += [f"## {group.capitalize()}", "", "| Measure | Value |", "|---|---|"]
        lines += [f"| {name} | {value} |" for name, value in figures.items() if name not in tables]
        lines.append("")
        for name, rows in tables.items():
            columns = list(next(iter(rows.values())))
            lines += [f"### {name}", "", "| class | " + " | ".join(columns) + " |", "|---|" + "---|" * len(columns)]
            lines += [f"| {key} | " + " | ".join(str(row[c]) for c in columns) + " |" for key, row in rows.items()]
            lines.append("")
    return "\n".join(lines)
