"""Review mode holds a passing answer for an agent instead of sending it; send mode is unchanged (D-11)."""

import json
import sqlite3
from pathlib import Path

import pytest

from evaluation import harness
from src.generate import DISCLOSURE, DISCLOSURES, ModelAnswer, compose_reply
from src.ingest import normalise
from src.logging_store import DecisionLog
from src.pipeline import Pipeline
from tests.fakes import GroundedFakeLLM
from tests.test_generate import PASSAGES

ROOT = Path(__file__).resolve().parent.parent
VALIDATION = ROOT / "Capstone_Pack" / "05_Datasets" / "validation_tickets.json"
ANSWERABLE = "One of our production api keys suddenly returns 401 and we need to rotate it"


@pytest.fixture(scope="module")
def send(tmp_path_factory):
    return Pipeline(DecisionLog(tmp_path_factory.mktemp("send") / "d.db", run_id="SEND"),
                    llm=GroundedFakeLLM(), mode="send", review_tiers=set())


def make(send, tmp_path, run_id="REVIEW", **kwargs):
    """A pipeline sharing the loaded classifier and index, with its own log and delivery settings."""
    return Pipeline(DecisionLog(tmp_path / "d.db", run_id=run_id), classifier=send.classifier,
                    retriever=send.retriever, llm=GroundedFakeLLM(), **kwargs)


def ticket(body=ANSWERABLE, **fields):
    return normalise({"ticket_id": fields.pop("ticket_id", "T"), "channel": "email",
                      "received_at": "2026-03-14T09:22:00Z", "body": body, **fields})


def outcome(pipeline):
    row = pipeline.log.outcomes()[-1]
    return row["action_taken"], json.loads(row["details"])


def test_send_mode_sends_with_the_send_disclosure(send):
    result = send.process(ticket())
    assert result.action == "auto_respond" and result.delivery_mode == "send"
    assert result.reply.endswith(DISCLOSURES["send"]) and result.escalation is None
    action, details = outcome(send)
    assert action == "auto_respond"
    assert details["delivery_mode"] == "send" and details["sent_to_customer"] and not details["requires_agent_approval"]


def test_review_mode_drafts_for_an_agent_and_sends_nothing(send, tmp_path):
    review = make(send, tmp_path, mode="review")
    result = review.process(ticket())
    assert result.action == "draft_for_review" and result.delivery_mode == "review"
    assert result.reply is None  # nothing reaches the customer
    assert result.cited_doc_ids and set(result.cited_doc_ids) <= {s["doc_id"] for s in result.sources}
    packet = result.escalation
    assert packet["needs_agent_approval"] is True
    assert packet["draft_reply"]["status"].startswith("awaiting agent approval")
    assert packet["draft_reply"]["text"].endswith(DISCLOSURES["review"])
    assert packet["relevant_documentation"] and packet["summary"]
    action, details = outcome(review)
    assert action == "draft_for_review"
    assert details["delivery_mode"] == "review" and details["requires_agent_approval"]
    assert not details["sent_to_customer"]
    assert review.log.counts() == {"classification": 1, "routing": 1, "generation": 1, "validation": 1,
                                   "outcome": 1}


def test_review_mode_still_blocks_and_escalates_bad_drafts(send, tmp_path):
    result = make(send, tmp_path, mode="review").process(ticket(f"{ANSWERABLE} PROMISE"))
    assert result.action == "block"
    assert result.escalation["needs_agent_approval"] is False
    assert result.escalation["draft_reply"]["status"].startswith("blocked")


def test_review_mode_leaves_policy_escalations_alone(send, tmp_path):
    result = make(send, tmp_path, mode="review").process(
        ticket("It would be very useful to set spend caps per project. Please add this."))
    assert result.action == "escalate" and result.route_rule == "policy_intent"


def test_review_tiers_hold_only_the_listed_tiers(send, tmp_path):
    tiered = make(send, tmp_path, mode="send", review_tiers={"Enterprise"})
    assert tiered.process(ticket(customer_tier="enterprise")).action == "draft_for_review"
    sent = tiered.process(ticket(customer_tier="standard"))
    assert sent.action == "auto_respond" and sent.reply.endswith(DISCLOSURES["send"])


def test_unknown_mode_is_refused(send, tmp_path):
    with pytest.raises(ValueError, match="delivery mode"):
        make(send, tmp_path, mode="publish")


def test_disclosures_are_honest_about_each_mode():
    assert DISCLOSURE == DISCLOSURES["send"]
    for text in DISCLOSURES.values():
        assert "drafted automatically" in text and "Sources" in text and "reply to this message" in text
    assert "without a person reviewing" in DISCLOSURES["send"] and "checked" not in DISCLOSURES["send"]
    assert "checked by a member of the support team" in DISCLOSURES["review"]
    answer = ModelAnswer(can_answer=True, answer_sentences=[{"text": "Create a new key.", "doc_ids": ["DOC-AUTH-004"]}])
    assert compose_reply(answer, PASSAGES).endswith(DISCLOSURES["send"])
    assert compose_reply(answer, PASSAGES, "review").endswith(DISCLOSURES["review"])


def test_metrics_count_drafts_separately_and_reconcile_in_both_modes(send, tmp_path):
    review = make(send, tmp_path, mode="review")
    _, sent_metrics = read(harness.run(VALIDATION, tmp_path / "out", tmp_path / "s.db", send))
    run_dir = harness.run(VALIDATION, tmp_path / "out", tmp_path / "r.db", review)
    results, metrics = read(run_dir)
    volume, business, governance = metrics["volume"], metrics["business"], metrics["governance"]

    drafted = sent_metrics["volume"]["auto_responded"]
    assert drafted > 0 and sent_metrics["volume"]["drafted_for_review"] == 0
    assert volume["drafted_for_review"] == drafted and volume["auto_responded"] == 0
    assert volume["escalated"] + volume["blocked_by_guardrails"] + drafted == len(results) == 80
    assert sum(volume["escalations_by_priority"].values()) == 80 - drafted
    assert metrics["run"]["auto_respond_mode"] == "review"

    assert business["first_contact_resolution_pct"] == 0.0
    assert business["drafted_for_review_pct"] == business["first_contact_resolution_if_drafts_approved_pct"]
    assert business["first_contact_resolution_if_drafts_approved_pct"] == \
        sent_metrics["business"]["first_contact_resolution_pct"]
    assert business["escalation_rate_pct"] == sent_metrics["business"]["escalation_rate_pct"]
    # the system's decision quality is the same; only delivery changed
    assert metrics["technical"]["routing_accuracy_pct"] == sent_metrics["technical"]["routing_accuracy_pct"]
    assert metrics["technical"]["citations_resolving_to_retrieved_pct"] == 100.0

    for m in (metrics, sent_metrics):
        assert m["governance"]["results_reconcile_with_tickets"] is True
        assert m["governance"]["decision_log_reconciles"] is True
        assert m["governance"]["escalations_with_packet_pct"] == 100.0
    assert governance["drafts_with_packet_pct"] == 100.0
    assert governance["private_data_in_review_drafts"] == 0
    with sqlite3.connect(tmp_path / "r.db") as connection:
        logged = dict(connection.execute("SELECT action_taken, COUNT(*) FROM decisions WHERE run_id = ? "
                                         "AND stage = 'outcome' GROUP BY action_taken", (run_dir.name,)).fetchall())
    assert logged.get("draft_for_review") == drafted and "auto_respond" not in logged
    assert "Delivery mode: review" in (run_dir / "report.md").read_text()


def read(run_dir):
    results = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
    return results, json.loads((run_dir / "metrics.json").read_text())
