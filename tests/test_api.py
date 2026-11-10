"""The API accepts a ticket from each channel, exposes health, the audit trail and metrics."""

import pytest
from fastapi.testclient import TestClient

from src import api, config
from src.logging_store import DecisionLog
from src.pipeline import Pipeline
from tests.fakes import GroundedFakeLLM


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db = tmp_path_factory.mktemp("api") / "decisions.db"
    original = config.DECISION_DB_PATH
    config.DECISION_DB_PATH = db
    with TestClient(api.app) as c:
        api.state["pipeline"] = Pipeline(DecisionLog(db, run_id="API-TEST"), llm=GroundedFakeLLM())
        yield c
    config.DECISION_DB_PATH = original


@pytest.mark.parametrize("channel", ["email", "chat", "docs_comment", "forum"])
def test_a_ticket_from_each_channel(client, channel):
    response = client.post("/tickets", json={"ticket_id": f"API-{channel}", "channel": channel,
                                             "body": "one of our production api keys suddenly returns 401"})
    assert response.status_code == 200
    body = response.json()
    assert body["channel"] == channel and body["action"] in ("auto_respond", "escalate", "block") and body["reason"]


def test_batch_and_malformed_input(client):
    response = client.post("/tickets", json=[{"body": "invoice is higher"}, "not an object", None])
    assert response.status_code == 200
    assert len(response.json()) == 3


def test_audit_trail_for_a_ticket(client):
    client.post("/tickets", json={"ticket_id": "AUDIT-1", "channel": "email", "body": "please add per-project caps"})
    stages = [d["stage"] for d in client.get("/decisions/AUDIT-1").json()]
    assert stages == ["ingest", "classification", "routing", "outcome"]  # ingest repaired the missing timestamp
    assert client.get("/decisions/NOPE").status_code == 404


def test_health_and_metrics(client):
    health = client.get("/health").json()
    assert health["status"] == "ok" and health["indexed_passages"] > 0
    assert health["auto_respond_mode"] in ("send", "review") and isinstance(health["review_tiers"], list)
    metrics = client.get("/metrics").text
    assert "tickets_processed_total" in metrics and "guardrail_blocks_total" in metrics
