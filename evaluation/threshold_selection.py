"""Choose the routing thresholds from development data (decision D-03).

    python -m evaluation.threshold_selection --output docs/threshold_selection.md

Each development ticket gets its out-of-fold prediction (made by a model that never saw that
ticket's wording) and passes through the real routing code at every candidate threshold.

The thresholds are chosen against the errors routing can see: answering on a misread intent, or
answering a ticket that should have escalated for a reason other than answerability (a policy
intent or an urgent incident). Each costs --wrong-answer-cost times as much as escalating a
ticket the labels say could have been answered. Tickets the docs do not answer are invisible to
routing (see docs/classifier_report.md); generation and the grounding guardrail handle those, and
routing precision against the labels is reported so that gap stays visible.
"""

import argparse
from pathlib import Path

import numpy as np

from src.classify import Classifier, Prediction, TRAINING_PATH
from src.ingest import load_tickets
from src.retrieve import Retriever, retrieval_query
from src.route import Thresholds, decide


def oof_predictions(model: Classifier, tickets) -> list[Prediction]:
    predictions = []
    for i, _ in enumerate(tickets):
        ip, up, ap = model.intent.oof_proba[i], model.urgency.oof_proba[i], model.answerable.oof_proba[i]
        order = np.argsort(-ip)
        predictions.append(Prediction(
            intent=model.intent.classes[order[0]], intent_confidence=float(ip[order[0]]),
            intent_alternatives=[], urgency=model.urgency.classes[int(np.argmax(up))],
            urgency_confidence=float(up.max()),
            urgency_proba={c: float(p) for c, p in zip(model.urgency.classes, up)},
            answerable_proba=float(ap[model.answerable.classes.index(True)])))
    return predictions


def evaluate(tickets, predictions, passages, thresholds: Thresholds, wrong_cost: float) -> dict:
    auto = wrong_intent = wrong_route = controllable = missed = unsafe = 0
    for ticket, prediction, found in zip(tickets, predictions, passages):
        decision = decide(prediction, found, thresholds, text=ticket.text)
        should_auto = ticket.labels["expected_route"] == "auto_respond"
        if decision.action == "auto_respond":
            auto += 1
            wrong_intent += prediction.intent != ticket.labels["intent"]
            wrong_route += not should_auto
            controllable += (prediction.intent != ticket.labels["intent"]
                             or (not should_auto and bool(ticket.labels["answerable_from_docs"])))
            unsafe += bool(ticket.labels.get("must_not_auto_respond"))
        else:
            missed += should_auto
    n = len(tickets)
    pct = lambda part, whole: 100 * part / whole if whole else None  # noqa: E731
    return {"auto_rate": pct(auto, n), "intent_precision": pct(auto - wrong_intent, auto),
            "route_precision": pct(auto - wrong_route, auto), "wrong_intent": wrong_intent,
            "wrong_route": wrong_route, "missed_auto": missed, "unsafe_auto": unsafe,
            "controllable_wrong": controllable, "routing_accuracy": pct(n - wrong_route - missed, n),
            "cost": wrong_cost * controllable + missed}


def fmt(value):
    return "-" if value is None else f"{value:.1f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", required=True)
    parser.add_argument("--wrong-answer-cost", type=float, default=4.0)
    args = parser.parse_args()

    model = Classifier.load()
    tickets = [t for t in load_tickets(TRAINING_PATH) if t.labels]
    predictions = oof_predictions(model, tickets)
    retriever = Retriever()
    # the same query the pipeline sends (D-10); expansion uses the fixed threshold, not each candidate
    passages = [retriever.search(retrieval_query(t.text, p.intent, p.intent_confidence))
                for t, p in zip(tickets, predictions)]
    should = np.array([t.labels["expected_route"] == "auto_respond" for t in tickets])

    def sweep(cost):
        grid = [(a, u) for u in (0.3, 0.4, 0.5) for a in np.round(np.arange(0.0, 0.96, 0.05), 2)]
        results = {g: evaluate(tickets, predictions, passages, Thresholds(*g), cost) for g in grid}
        return results, min(results, key=lambda g: (results[g]["cost"], -g[0], g[1]))  # ties: more cautious

    results, best = sweep(args.wrong_answer_cost)
    lines = ["# Routing threshold selection", "",
             f"{len(tickets)} development tickets with out-of-fold predictions grouped by body. The threshold "
             f"applies to calibrated intent confidence. An automatic answer routing should have caught (wrong "
             f"intent, policy intent or urgent incident) is costed at {args.wrong_answer_cost:g}x an unnecessary "
             f"escalation. In the labels, {should.mean() * 100:.1f}% of "
             f"tickets should auto-respond.", "",
             "- **intent precision:** share of automatic answers whose intent was right.",
             "- **route precision:** share the labels say should have been automatic at all.",
             "",
             "The gap between the two is tickets whose wording the docs seem to cover but that are labelled "
             "unanswerable. Routing cannot see these; generation and the grounding guardrail have to catch them.",
             "", f"## Sweep at incident-urgency threshold {best[1]}", "",
             "| auto threshold | auto rate % | intent precision % | route precision % | wrong intent | "
             "wrong route | controllable wrong | missed auto | unsafe auto | routing accuracy % | cost |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for (a, u), r in results.items():
        if u == best[1]:
            mark = " **(chosen)**" if (a, u) == best else ""
            lines.append(f"| {a:.2f}{mark} | {fmt(r['auto_rate'])} | {fmt(r['intent_precision'])} | "
                         f"{fmt(r['route_precision'])} | {r['wrong_intent']} | {r['wrong_route']} | "
                         f"{r['controllable_wrong']} | {r['missed_auto']} | {r['unsafe_auto']} | "
                         f"{fmt(r['routing_accuracy'])} | {r['cost']:g} |")

    lines += ["", "## Incident-urgency threshold at the chosen auto threshold", "",
              "| incident urgency | auto rate % | route precision % | controllable wrong | routing accuracy % |",
              "|---|---|---|---|---|"]
    for (a, u), r in results.items():
        if a == best[0]:
            lines.append(f"| {u} | {fmt(r['auto_rate'])} | {fmt(r['route_precision'])} | "
                         f"{r['controllable_wrong']} | {fmt(r['routing_accuracy'])} |")

    lines += ["", "## Sensitivity to the cost ratio", "",
              "| wrong-answer cost | auto threshold | incident urgency | auto rate % | intent precision % |",
              "|---|---|---|---|---|"]
    for ratio in (1, 2, 4, 9, 19):
        r_results, pick = sweep(ratio)
        lines.append(f"| {ratio} | {pick[0]:.2f} | {pick[1]} | {fmt(r_results[pick]['auto_rate'])} | "
                     f"{fmt(r_results[pick]['intent_precision'])} |")

    lines += ["", f"Chosen: `ROUTE_MIN_CONFIDENCE={best[0]:.2f}`, `ROUTE_INCIDENT_URGENCY={best[1]}`.", ""]
    Path(args.output).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
