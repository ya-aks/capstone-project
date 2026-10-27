"""The harness processes any tickets file unattended and accounts for every ticket (A5, A8, A9, A10)."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from evaluation import harness
from src.logging_store import DecisionLog
from src.pipeline import Pipeline
from tests.fakes import GroundedFakeLLM

ROOT = Path(__file__).resolve().parent.parent
VALIDATION = ROOT / "Capstone_Pack" / "05_Datasets" / "validation_tickets.json"


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    """One loaded pipeline for the module; each harness run gives it a fresh decision log."""
    return Pipeline(DecisionLog(tmp_path_factory.mktemp("log") / "setup.db"), llm=GroundedFakeLLM())


def write_tickets(path, records):
    path.write_text(json.dumps(records), encoding="utf-8")
    return path


def read_run(run_dir):
    results = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
    metrics = json.loads((run_dir / "metrics.json").read_text())
    return results, metrics


def outcome_rows(db, run_id):
    with sqlite3.connect(db) as connection:
        return connection.execute("SELECT ticket_id, action_taken, reason FROM decisions "
                                  "WHERE run_id = ? AND stage = 'outcome'", (run_id,)).fetchall()


MIXED = [
    {"ticket_id": "A", "channel": "email", "subject": "s", "body": "our deployment keeps failing the health check"},
    {"ticket_id": "B", "channel": "chat", "body": ""},
    "not an object",
    None,
    {"ticket_id": "A", "channel": "forum", "body": "duplicate id, asking how to rotate an api key"},
]


def test_every_ticket_in_a_mixed_file_gets_one_result_and_one_logged_outcome(tmp_path, pipeline):
    db = tmp_path / "decisions.db"
    run_dir = harness.run(write_tickets(tmp_path / "in.json", MIXED), tmp_path / "out", db, pipeline)
    results, metrics = read_run(run_dir)
    assert len(results) == len(MIXED)
    assert len(outcome_rows(db, run_dir.name)) == len(MIXED)
    assert metrics["governance"]["results_reconcile_with_tickets"] is True
    assert metrics["governance"]["decision_log_reconciles"] is True
    assert all(r["reason"] for r in results)
    assert (run_dir / "report.md").exists()


def test_pipeline_exception_escalates_and_is_still_logged(tmp_path, pipeline, monkeypatch):
    original = Pipeline.process

    def explode(self, ticket):
        if ticket.ticket_id == "BAD":
            raise RuntimeError("boom")
        return original(self, ticket)

    monkeypatch.setattr(Pipeline, "process", explode)
    db = tmp_path / "decisions.db"
    records = [{"ticket_id": "OK", "channel": "email", "body": "invoice is higher than usual"},
               {"ticket_id": "BAD", "channel": "email", "body": "b"}]
    run_dir = harness.run(write_tickets(tmp_path / "in.json", records), tmp_path / "out", db, pipeline)
    results, metrics = read_run(run_dir)
    bad = next(r for r in results if r["ticket_id"] == "BAD")
    assert bad["action"] == "escalate" and "boom" in bad["error"]
    assert metrics["volume"]["pipeline_errors"] == 1
    assert metrics["governance"]["decision_log_reconciles"] is True


def test_same_ticket_twice_gets_the_same_decision(tmp_path, pipeline):
    ticket = {"ticket_id": "T", "channel": "chat", "body": "one of our production keys started returning 401"}
    path = write_tickets(tmp_path / "in.json", [ticket, ticket])
    first, second = read_run(harness.run(path, tmp_path / "out", tmp_path / "d.db", pipeline))[0]
    for field in ("action", "reason", "intent", "intent_confidence", "route_rule", "sources"):
        assert first[field] == second[field]


def test_two_runs_in_the_same_second_do_not_collide(tmp_path, pipeline):
    path = write_tickets(tmp_path / "in.json", [{"ticket_id": "A", "channel": "email", "body": "a"}])
    db = tmp_path / "d.db"
    assert harness.run(path, tmp_path / "out", db, pipeline) != harness.run(path, tmp_path / "out", db, pipeline)


def test_validation_set_with_a_working_model(tmp_path, pipeline):
    run_dir = harness.run(VALIDATION, tmp_path / "out", tmp_path / "d.db", pipeline)
    results, metrics = read_run(run_dir)
    assert len(results) == 80
    assert metrics["volume"]["auto_responded"] > 0
    assert metrics["technical"]["citations_resolving_to_retrieved_pct"] == 100.0
    assert metrics["governance"]["private_data_in_sent_replies"] == 0
    assert metrics["governance"]["escalations_with_packet_pct"] == 100.0
    assert metrics["governance"]["decision_log_reconciles"] is True


def test_command_line_outage_drill_over_validation_set(tmp_path):
    """The provider disconnected entirely: every ticket still ends in a logged escalation (A9, A11)."""
    db = tmp_path / "decisions.db"
    completed = subprocess.run(
        [sys.executable, "-m", "evaluation.harness", "--input", str(VALIDATION), "--output", str(tmp_path / "out"),
         "--decision-log", str(db), "--no-llm"],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )
    assert completed.returncode == 0, completed.stderr
    (run_dir,) = (tmp_path / "out").iterdir()
    results, metrics = read_run(run_dir)
    assert len(results) == 80
    assert metrics["volume"]["by_channel"] == {"email": 31, "chat": 22, "docs_comment": 16, "forum": 11}
    assert metrics["volume"]["auto_responded"] == 0
    assert metrics["governance"]["escalations_with_packet_pct"] == 100.0
    assert metrics["governance"]["decision_log_reconciles"] is True
    assert metrics["governance"]["auto_responses_to_must_escalate_tickets"] == 0
    assert "intent_per_class" in metrics["technical"]


def test_missing_input_exits_with_a_message(tmp_path):
    completed = subprocess.run(
        [sys.executable, "-m", "evaluation.harness", "--input", str(tmp_path / "nope.json"), "--output", str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert completed.returncode != 0
    assert "input file not found" in completed.stderr
