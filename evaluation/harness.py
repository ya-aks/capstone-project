"""Run the full pipeline over a tickets file, unattended, and write a metrics report (A9, A10).

    python -m evaluation.harness --input Capstone_Pack/05_Datasets/validation_tickets.json \\
                                 --output evaluation/results/

Each run writes to its own folder under --output:
    results.jsonl   one terminal outcome per ticket
    metrics.json    the figures from evaluation.metrics
    report.md       the same figures as a readable table

Decisions go to the SQLite decision log (DATABASE_URL, or --decision-log), tagged with the run id.
Each ticket goes through Pipeline.handle: a ticket that makes the pipeline raise is escalated with
the error recorded, never dropped, and still gets its outcome record so the log reconciles.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from prometheus_client import start_http_server
from tqdm import tqdm

from evaluation.metrics import compute_metrics, render_markdown
from src import config
from src.ingest import load_tickets
from src.llm import OfflineClient
from src.logging_store import DecisionLog
from src.pipeline import Pipeline


def run(input_path: str, output_dir: str, decision_log_path: str | Path | None = None,
        pipeline: Pipeline | None = None, no_llm: bool = False, metrics_port: int | None = None) -> Path:
    started_at = datetime.now(timezone.utc)
    run_id = started_at.strftime("%Y%m%dT%H%M%SZ")
    run_dir = Path(output_dir) / run_id
    suffix = 1
    while run_dir.exists():
        run_dir = Path(output_dir) / f"{run_id}-{suffix}"
        suffix += 1
    run_dir.mkdir(parents=True)

    if metrics_port:
        start_http_server(metrics_port)  # Prometheus can scrape the run while it is in progress
    tickets = load_tickets(input_path)
    log = DecisionLog(decision_log_path or config.DECISION_DB_PATH, run_id=run_dir.name)
    pipeline = pipeline or Pipeline(log, llm=OfflineClient() if no_llm else None)
    pipeline.log = log
    if no_llm:
        pipeline.llm = OfflineClient()
    results = []
    with open(run_dir / "results.jsonl", "w", encoding="utf-8") as out:
        for ticket in tqdm(tickets, desc="tickets", unit="ticket"):
            result = pipeline.handle(ticket)
            results.append(result)
            out.write(result.model_dump_json() + "\n")
            out.flush()  # partial results survive if the process is killed

    metrics = compute_metrics(tickets, results, log.counts())
    log.close()
    run_info = {"run_id": run_dir.name, "input": str(input_path), "decision_log": str(log.path),
                "model_provider": "disabled (--no-llm)" if no_llm else config.LLM_BASE_URL,
                "models": config.LLM_MODELS,
                "auto_respond_mode": pipeline.mode, "review_tiers": sorted(pipeline.review_tiers),
                "started_at": started_at.isoformat(),
                "duration_s": round((datetime.now(timezone.utc) - started_at).total_seconds(), 2)}
    (run_dir / "metrics.json").write_text(json.dumps({"run": run_info, **metrics}, indent=2), encoding="utf-8")
    (run_dir / "report.md").write_text(render_markdown(metrics, run_info), encoding="utf-8")
    return run_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Process a tickets file end to end and report metrics.")
    parser.add_argument("--input", required=True, help="tickets file (JSON array, {'tickets': [...]}, or JSON Lines)")
    parser.add_argument("--output", required=True, help="directory to write the run folder into")
    parser.add_argument("--decision-log", help=f"SQLite file for the decision log (default {config.DECISION_DB_PATH})")
    parser.add_argument("--no-llm", action="store_true",
                        help="outage drill: never call the model provider, so every would-be answer escalates")
    parser.add_argument("--metrics-port", type=int, help="expose Prometheus metrics on this port during the run")
    args = parser.parse_args()

    if not Path(args.input).is_file():
        sys.exit(f"input file not found: {args.input}")
    run_dir = run(args.input, args.output, args.decision_log, no_llm=args.no_llm, metrics_port=args.metrics_port)
    print(f"run complete: {run_dir}")
    print((run_dir / "report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
