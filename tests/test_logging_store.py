"""Decision records persist with the governance fields and can be reconciled (A8)."""

import sqlite3

from src.logging_store import DecisionLog, summarise


def test_records_persist_with_json_fields(tmp_path):
    log = DecisionLog(tmp_path / "d.db", run_id="RUN-1")
    log.record("T-1", "routing", "escalate", "Escalated: low confidence.", confidence=0.4, threshold=0.95,
               sources_used=[{"doc_id": "DOC-1", "score": 0.5}], requirement_ids=["A5"])
    log.record("T-1", "outcome", "escalate", "Escalated: low confidence.")
    log.close()

    reopened = DecisionLog(tmp_path / "d.db", run_id="RUN-1")
    assert reopened.counts() == {"routing": 1, "outcome": 1}
    (outcome,) = reopened.outcomes()
    assert outcome["ticket_id"] == "T-1" and outcome["reason"]
    with sqlite3.connect(tmp_path / "d.db") as connection:
        sources, requirements = connection.execute(
            "SELECT sources_used, requirement_ids FROM decisions WHERE stage = 'routing'").fetchone()
    assert '"DOC-1"' in sources and requirements == '["A5"]'


def test_runs_are_counted_separately(tmp_path):
    first = DecisionLog(tmp_path / "d.db", run_id="A")
    second = DecisionLog(tmp_path / "d.db", run_id="B")
    first.record("T", "outcome", "escalate", "r")
    assert second.counts() == {}
    assert first.counts() == {"outcome": 1}


def test_summary_is_bounded():
    assert len(summarise("word " * 200)) <= 160
    assert summarise("  short   text ") == "short text"
