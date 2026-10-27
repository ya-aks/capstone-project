"""Compare chunking strategies and query fields on retrieval quality, then report a threshold.

    python -m evaluation.chunking_comparison --input Capstone_Pack/05_Datasets/development_tickets.json \\
                                             --output docs/chunking_comparison.md

Retrieval is not trained on tickets, so any labelled file can be used. Tickets with identical
text are counted once: the development set repeats 216 distinct bodies across 500 tickets, and
counting repeats would weight a few phrasings many times over.
"""

import argparse
import json
import statistics
import time
from pathlib import Path

from sklearn.metrics import roc_auc_score

from src.ingest import load_tickets
from src.retrieve import STRATEGIES, Retriever

QUERY_FIELDS = {"text": lambda t: t.text, "body": lambda t: t.body or t.text}
K = 5


def unique_labelled(tickets):
    seen, kept = set(), []
    for ticket in tickets:
        if ticket.labels and ticket.text not in seen:
            seen.add(ticket.text)
            kept.append(ticket)
    return kept


def evaluate(retriever: Retriever, tickets, query_field: str) -> dict:
    rows, latencies = [], []
    for ticket in tickets:
        started = time.perf_counter()
        ranked = retriever.rank(QUERY_FIELDS[query_field](ticket), k=K)
        latencies.append((time.perf_counter() - started) * 1000)
        expected = set(ticket.labels.get("expected_doc_ids") or [])
        ids = [p.doc_id for p in ranked]
        first_hit = next((i for i, d in enumerate(ids) if d in expected), None)
        rows.append({"expected": expected, "ids": ids, "first_hit": first_hit,
                     "top_score": ranked[0].score if ranked else 0.0,
                     "fluency": ticket.language_fluency})

    answerable = [r for r in rows if r["expected"]]

    def hit_at(k, subset):
        return round(100 * sum(1 for r in subset if r["first_hit"] is not None and r["first_hit"] < k)
                     / len(subset), 1) if subset else None

    by_fluency = {f: hit_at(3, [r for r in answerable if r["fluency"] == f]) for f in ("fluent", "non_fluent")}
    labels = [1 if r["expected"] else 0 for r in rows]
    return {
        "answerable_tickets": len(answerable),
        "unanswerable_tickets": len(rows) - len(answerable),
        "hit@1": hit_at(1, answerable),
        "hit@3": hit_at(3, answerable),
        "hit@5": hit_at(5, answerable),
        "all_expected@5": round(100 * sum(1 for r in answerable if r["expected"] <= set(r["ids"]))
                                / len(answerable), 1),
        "mrr": round(statistics.mean(1 / (r["first_hit"] + 1) if r["first_hit"] is not None else 0
                                     for r in answerable), 3),
        "hit@3_fluent": by_fluency["fluent"],
        "hit@3_non_fluent": by_fluency["non_fluent"],
        "answerable_vs_not_auc": round(roc_auc_score(labels, [r["top_score"] for r in rows]), 3),
        "latency_ms_p50": round(statistics.median(latencies), 1),
        "_rows": rows,
    }


def threshold_table(rows, thresholds):
    """For each threshold: how many answerable tickets keep a correct passage, how many
    unanswerable tickets are correctly left with nothing."""
    answerable = [r for r in rows if r["expected"]]
    unanswerable = [r for r in rows if not r["expected"]]
    table = []
    for th in thresholds:
        kept_correct = sum(1 for r in answerable if r["first_hit"] is not None and r["top_score"] >= th)
        rejected = sum(1 for r in unanswerable if r["top_score"] < th)
        table.append((th, round(100 * kept_correct / len(answerable), 1),
                      round(100 * rejected / len(unanswerable), 1) if unanswerable else None))
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True, help="markdown report path")
    args = parser.parse_args()

    tickets = unique_labelled(load_tickets(args.input))
    results = {}
    for strategy in STRATEGIES:
        retriever = Retriever(strategy, min_score=0.0)
        for field in QUERY_FIELDS:
            results[(strategy, field)] = evaluate(retriever, tickets, field)

    columns = ["hit@1", "hit@3", "hit@5", "all_expected@5", "mrr", "hit@3_fluent", "hit@3_non_fluent",
               "answerable_vs_not_auc", "latency_ms_p50"]
    sample = next(iter(results.values()))
    lines = ["# Chunking comparison", "",
             f"Input: `{args.input}`, {len(tickets)} distinct labelled tickets "
             f"({sample['answerable_tickets']} answerable from docs, {sample['unanswerable_tickets']} not). "
             f"Embedding model all-MiniLM-L6-v2. Hit@k means at least one expected document ranked in the "
             f"top k; all_expected@5 means every expected document did. AUC measures how well the top "
             f"retrieval score separates answerable from unanswerable tickets.", "",
             "| strategy | query | " + " | ".join(columns) + " |",
             "|---|---|" + "---|" * len(columns)]
    for (strategy, field), r in results.items():
        lines.append(f"| {strategy} | {field} | " + " | ".join(str(r[c]) for c in columns) + " |")

    best_key = max(results, key=lambda key: (results[key]["hit@3"], results[key]["mrr"]))
    best = results[best_key]
    lines += ["", f"## Relevance threshold for `{best_key[0]}` / `{best_key[1]}`", "",
              "| min score | answerable tickets keeping a correct passage % | unanswerable tickets left empty % |",
              "|---|---|---|"]
    for th, kept, rejected in threshold_table(best["_rows"], [i / 20 for i in range(2, 13)]):
        lines.append(f"| {th:.2f} | {kept} | {rejected} |")
    lines.append("")

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    raw = {f"{s}/{f}": {k: v for k, v in r.items() if k != "_rows"} for (s, f), r in results.items()}
    Path(args.output).with_suffix(".json").write_text(json.dumps(raw, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
