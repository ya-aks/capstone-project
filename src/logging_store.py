"""The persistent decision log (A8, Governance Framework section 1).

Every stage that takes a decision writes one record, and every ticket ends with exactly one
"outcome" record. Reconciliation counts outcome records against tickets processed: a gap means
a path through the system decided something without recording it.
"""

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
    decision_id     TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    run_id          TEXT NOT NULL,
    ticket_id       TEXT NOT NULL,
    stage           TEXT NOT NULL,   -- ingest | classification | routing | generation | validation | outcome
    input_summary   TEXT,
    model_name      TEXT,
    model_version   TEXT,
    prediction      TEXT,
    confidence      REAL,
    alternatives    TEXT,            -- JSON list of {value, confidence}
    sources_used    TEXT,            -- JSON list of {doc_id, chunk_id, score}
    threshold       REAL,
    action_taken    TEXT NOT NULL,
    reason          TEXT NOT NULL,
    guardrails      TEXT,            -- JSON object of guardrail name to result
    prompt_version  TEXT,
    requirement_ids TEXT,            -- JSON list
    details         TEXT             -- JSON object for anything stage specific
);
CREATE INDEX IF NOT EXISTS decisions_run ON decisions (run_id, stage);
CREATE INDEX IF NOT EXISTS decisions_ticket ON decisions (ticket_id);
"""

JSON_FIELDS = ("alternatives", "sources_used", "guardrails", "requirement_ids", "details")


def summarise(text: str, limit: int = 160) -> str:
    """Enough of the ticket to recognise it in an audit, without storing the whole message."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


class DecisionLog:
    def __init__(self, path: Path = config.DECISION_DB_PATH, run_id: str | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        # the API serves requests from a thread pool, so one connection is shared behind a lock
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.lock = threading.Lock()
        self.connection.executescript(SCHEMA)

    def record(self, ticket_id: str, stage: str, action_taken: str, reason: str, **fields: Any) -> str:
        decision_id = str(uuid.uuid4())
        row = {"decision_id": decision_id, "created_at": datetime.now(timezone.utc).isoformat(),
               "run_id": self.run_id, "ticket_id": ticket_id, "stage": stage,
               "action_taken": action_taken, "reason": reason}
        for key, value in fields.items():
            row[key] = json.dumps(value, default=str) if key in JSON_FIELDS and value is not None else value
        columns = ", ".join(row)
        placeholders = ", ".join(f":{key}" for key in row)
        with self.lock, self.connection:  # commit per record, so a crash loses at most the record in flight
            self.connection.execute(f"INSERT INTO decisions ({columns}) VALUES ({placeholders})", row)
        return decision_id

    def outcomes(self, run_id: str | None = None) -> list[dict]:
        cursor = self.connection.execute(
            "SELECT * FROM decisions WHERE run_id = ? AND stage = 'outcome' ORDER BY created_at",
            (run_id or self.run_id,))
        names = [c[0] for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def counts(self, run_id: str | None = None) -> dict[str, int]:
        cursor = self.connection.execute(
            "SELECT stage, COUNT(*) FROM decisions WHERE run_id = ? GROUP BY stage", (run_id or self.run_id,))
        return dict(cursor.fetchall())

    def close(self) -> None:
        self.connection.close()
