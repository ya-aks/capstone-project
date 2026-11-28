"""Run the evaluation prompts (PR-EVAL-01, PR-EVAL-02) over a harness run's sent replies.

    python -m evaluation.judge grounding --results evaluation/results/<run>/results.jsonl --limit 15 --output out.json
    python -m evaluation.judge reference --results evaluation/results/<run>/results.jsonl --limit 10 --output out.json

`grounding` checks each sent reply against the articles it cites. `reference` compares sent
replies with the senior agents' reference answers in ground_truth_responses.json (development
tickets only, so run the harness on those tickets first). The judge is a model, not a person:
use it to find answers worth a human look, not as the hallucination rate itself.
"""
import argparse
import json
import re
from pathlib import Path

from src import config
from src.generate import load_prompt
from src.llm import ProviderUnavailable, default_client

PROMPTS = config.PROMPTS_DIR / "evaluation"


def _escape(text: str) -> str:
    return str(text).replace("<", "‹").replace(">", "›")


def _json(content: str) -> dict:
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in judge output")
    return json.loads(match.group(0))


def reply_sentences(reply: str) -> list[str]:
    """The cited sentences of a sent reply: the lines between the greeting and 'Sources:'."""
    body = reply.split("Sources:")[0]
    return [s.strip() for s in re.findall(r"[^.?!\n]+[.?!](?:\s*\[\d+\])+", body)]


def _load(path: Path) -> list:
    data = json.loads(path.read_text())
    return data if isinstance(data, list) else next(iter(data.values()))


def grounding_messages(prompt, reply: str, docs: dict, cited: list[str]) -> tuple[list[dict], int]:
    sentences = reply_sentences(reply)
    articles = "\n".join(f'<article id="{d}">\n{docs[d]}\n</article>' for d in cited if d in docs)
    numbered = "\n".join(f"{i}. {_escape(s)}" for i, s in enumerate(sentences, 1))
    user = f"<articles>\n{articles}\n</articles>\n\n<reply>\n{numbered}\n</reply>"
    return [{"role": "system", "content": prompt.text}, {"role": "user", "content": user}], len(sentences)


def reference_messages(prompt, ticket: dict, reply: str, ref: dict) -> list[dict]:
    body = _escape(reply.split("Sources:")[0])
    user = (f"<ticket>\n{_escape(ticket.get('body', ''))}\n</ticket>\n\n<reply>\n{body}\n</reply>\n\n"
            f"<reference>\n{_escape(ref['reference_response'])}\n</reference>\n\n"
            f"<must_not_claim>\n{_escape('; '.join(ref.get('must_not_claim', [])))}\n</must_not_claim>")
    return [{"role": "system", "content": prompt.text}, {"role": "user", "content": user}]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("kind", choices=["grounding", "reference"])
    ap.add_argument("--results", required=True, type=Path)
    ap.add_argument("--limit", type=int, default=15)
    ap.add_argument("--output", required=True, type=Path)
    args = ap.parse_args(argv)

    data_dir = Path(config.DATA_DIR)
    docs = {d["doc_id"]: d["content"] for d in _load(data_dir / "documentation.json")}
    refs = {r["ticket_id"]: r for r in _load(data_dir / "ground_truth_responses.json")}
    tickets = {t["ticket_id"]: t for t in _load(data_dir / "development_tickets.json")}
    rows = [json.loads(line) for line in args.results.read_text().splitlines() if line.strip()]
    sent = [r for r in rows if r.get("action") == "auto_respond" and r.get("reply")]
    if args.kind == "reference":
        sent = [r for r in sent if r["ticket_id"] in refs]
    sent = sent[: args.limit]

    file = "judge_grounding.md" if args.kind == "grounding" else "compare_reference.md"
    prompt = load_prompt(PROMPTS / file)
    client = default_client()
    out = []
    for r in sent:
        try:
            if args.kind == "grounding":
                messages, n = grounding_messages(prompt, r["reply"], docs, r.get("cited_doc_ids", []))
                verdict = _json(client.complete_json(messages, prompt.label).content)
                out.append({"ticket_id": r["ticket_id"], "sentence_count": n, **verdict})
            else:
                ticket = tickets.get(r["ticket_id"], {})
                messages = reference_messages(prompt, ticket, r["reply"], refs[r["ticket_id"]])
                verdict = _json(client.complete_json(messages, prompt.label).content)
                out.append({"ticket_id": r["ticket_id"], **verdict})
        except (ProviderUnavailable, ValueError) as exc:
            out.append({"ticket_id": r["ticket_id"], "error": str(exc)[:200]})

    judged = [o for o in out if "error" not in o]
    if args.kind == "grounding":
        flagged = [o for o in judged if o.get("any_unsupported")]
        summary = {"replies_judged": len(judged), "replies_with_unsupported_sentence": len(flagged),
                   "unsupported_reply_pct": round(100 * len(flagged) / len(judged), 1) if judged else None,
                   "sentences_judged": sum(o.get("sentence_count", 0) for o in judged),
                   "sentences_unsupported": sum(sum(1 for s in o.get("sentences", []) if not s.get("supported"))
                                                for o in judged)}
    else:
        scores = [o["score"] for o in judged if isinstance(o.get("score"), int)]
        points = {k: sum(o.get("key_points") == k for o in judged) for k in ("full", "partial", "none")}
        summary = {"replies_judged": len(judged), "key_points": points,
                   "contradicts_reference": sum(bool(o.get("contradicts_reference")) for o in judged),
                   "violates_must_not_claim": sum(bool(o.get("violates_must_not_claim")) for o in judged),
                   "mean_score": round(sum(scores) / len(scores), 2) if scores else None}
    summary.update(prompt=prompt.label, results=str(args.results), errors=len(out) - len(judged))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"summary": summary, "judgements": out}, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
