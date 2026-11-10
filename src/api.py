"""The HTTP interface: submit tickets, check health, read the audit trail, scrape metrics.

    python -m src.api                  # serves on http://localhost:8000, docs at /docs

    curl -X POST localhost:8000/tickets -H 'Content-Type: application/json' \\
         -d '{"ticket_id": "T-1", "channel": "chat", "body": "my api key returns 401"}'
"""

import json
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

import uvicorn
from fastapi import Body, FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from src import config
from src.ingest import normalise
from src.logging_store import JSON_FIELDS, DecisionLog
from src.pipeline import Pipeline
from src.route import auto_respond_enabled

state: dict[str, Any] = {}
EXAMPLE = {"ticket_id": "T-1", "channel": "email", "subject": "Login fails",
           "body": "The console says invalid credentials."}


@asynccontextmanager
async def lifespan(app: FastAPI):
    run_id = "api-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    state["pipeline"] = Pipeline(DecisionLog(config.DECISION_DB_PATH, run_id=run_id))
    yield
    state["pipeline"].log.close()


app = FastAPI(title="CloudServe support triage", version="1.0.0", lifespan=lifespan,
              description="Answers what the documentation supports, with citations; escalates everything else "
                          "with context attached.")


@app.post("/tickets")
def submit(payload: Any = Body(..., examples=[EXAMPLE])):
    """Process one ticket object, or a list of them. Each gets exactly one result."""
    pipeline: Pipeline = state["pipeline"]
    records = payload if isinstance(payload, list) else [payload]
    results = [pipeline.handle(normalise(raw, i)).model_dump(mode="json") for i, raw in enumerate(records)]
    return results if isinstance(payload, list) else results[0]


@app.get("/health")
def health():
    pipeline: Pipeline = state["pipeline"]
    llm = pipeline.llm
    breaker_open = getattr(llm, "open_until", 0) > getattr(llm, "clock", lambda: 0)()
    return {"status": "ok", "auto_respond_enabled": auto_respond_enabled(),
            "auto_respond_mode": pipeline.mode, "review_tiers": sorted(pipeline.review_tiers),
            "classifier_version": pipeline.classifier.version,
            "indexed_passages": pipeline.retriever.collection.count(),
            "models": config.LLM_MODELS, "provider_circuit_open": breaker_open,
            "decision_log": str(config.DECISION_DB_PATH), "run_id": pipeline.log.run_id}


@app.get("/decisions/{ticket_id}")
def decisions(ticket_id: str):
    """Every logged decision for a ticket, oldest first: the audit trail behind one outcome."""
    connection = sqlite3.connect(config.DECISION_DB_PATH)
    connection.row_factory = sqlite3.Row
    rows = connection.execute("SELECT * FROM decisions WHERE ticket_id = ? ORDER BY created_at",
                              (ticket_id,)).fetchall()
    connection.close()
    if not rows:
        raise HTTPException(404, f"no decisions logged for {ticket_id}")
    return [{k: (json.loads(row[k]) if k in JSON_FIELDS and row[k] else row[k]) for k in row.keys()} for row in rows]


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def main() -> None:
    uvicorn.run(app, host=os.getenv("API_HOST", "127.0.0.1"), port=int(os.getenv("API_PORT", "8000")))


if __name__ == "__main__":
    main()
