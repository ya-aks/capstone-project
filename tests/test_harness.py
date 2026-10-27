"""The harness processes any tickets file unattended and accounts for every ticket (A9, A10)."""

import json
import subprocess
import sys
from pathlib import Path

from evaluation import harness

ROOT = Path(__file__).resolve().parent.parent
VALIDATION = ROOT / "Capstone_Pack" / "05_Datasets" / "validation_tickets.json"


def write_tickets(path, records):
    path.write_text(json.dumps(records), encoding="utf-8")
    return path


def read_run(run_dir):
    results = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
    metrics = json.loads((run_dir / "metrics.json").read_text())
    return results, metrics


def test_every_ticket_in_a_mixed_file_gets_one_result(tmp_path):
    records = [
        {"ticket_id": "A", "channel": "email", "subject": "s", "body": "deploy failing"},
        {"ticket_id": "B", "channel": "chat", "body": ""},
        "not an object",
        None,
        {"ticket_id": "A", "channel": "forum", "body": "duplicate id"},
    ]
    run_dir = harness.run(write_tickets(tmp_path / "in.json", records), tmp_path / "out")
    results, metrics = read_run(run_dir)
    assert len(results) == len(records)
    assert metrics["governance"]["results_reconcile_with_tickets"] is True
    assert (run_dir / "report.md").exists()


def test_pipeline_exception_escalates_instead_of_stopping(tmp_path, monkeypatch):
    def explode(ticket):
        if ticket.ticket_id == "BAD":
            raise RuntimeError("boom")
        return original(ticket)

    original = harness.pipeline.process
    monkeypatch.setattr(harness.pipeline, "process", explode)
    records = [{"ticket_id": "OK", "channel": "email", "body": "a"},
               {"ticket_id": "BAD", "channel": "email", "body": "b"}]
    results, metrics = read_run(harness.run(write_tickets(tmp_path / "in.json", records), tmp_path / "out"))
    bad = next(r for r in results if r["ticket_id"] == "BAD")
    assert bad["action"] == "escalate" and "boom" in bad["error"]
    assert metrics["volume"]["pipeline_errors"] == 1
    assert metrics["volume"]["tickets_processed"] == 2


def test_two_runs_in_the_same_second_do_not_collide(tmp_path):
    path = write_tickets(tmp_path / "in.json", [{"ticket_id": "A", "channel": "email", "body": "a"}])
    assert harness.run(path, tmp_path / "out") != harness.run(path, tmp_path / "out")


def test_command_line_run_over_validation_set(tmp_path):
    completed = subprocess.run(
        [sys.executable, "-m", "evaluation.harness", "--input", str(VALIDATION), "--output", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )
    assert completed.returncode == 0, completed.stderr
    (run_dir,) = tmp_path.iterdir()
    results, metrics = read_run(run_dir)
    assert len(results) == 80
    assert metrics["volume"]["by_channel"] == {"email": 31, "chat": 22, "docs_comment": 16, "forum": 11}


def test_missing_input_exits_with_a_message(tmp_path):
    completed = subprocess.run(
        [sys.executable, "-m", "evaluation.harness", "--input", str(tmp_path / "nope.json"), "--output", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert completed.returncode != 0
    assert "input file not found" in completed.stderr
