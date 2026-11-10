"""Routing is deterministic, policy comes before confidence, and every decision has a reason (A5)."""

import pytest

from src import config
from src.classify import Prediction
from src.retrieve import Passage
from src.route import POLICY_ESCALATE, Thresholds, decide

PASSAGE = Passage("DOC-AUTH-004", "DOC-AUTH-004#0", "API key rotation", "all", 0.6, "text")
THRESHOLDS = Thresholds(auto=0.9, incident_high_urgency=0.3)


def prediction(intent="api_key_issue", confidence=0.99, p_high=0.1, **overrides):
    values = dict(intent=intent, intent_confidence=confidence, intent_alternatives=[], urgency="medium",
                  urgency_confidence=0.6, urgency_proba={"high": p_high, "medium": 0.9 - p_high, "low": 0.1},
                  answerable_proba=0.7)
    return Prediction(**{**values, **overrides})


def test_confident_answerable_ticket_auto_responds():
    decision = decide(prediction(), [PASSAGE], THRESHOLDS)
    assert decision.action == "auto_respond"
    assert "DOC-AUTH-004" in decision.reason


@pytest.mark.parametrize("intent", sorted(POLICY_ESCALATE))
def test_policy_intents_escalate_however_confident(intent):
    decision = decide(prediction(intent=intent, confidence=1.0), [PASSAGE], THRESHOLDS)
    assert decision.action == "escalate"
    assert decision.rule == "policy_intent"


@pytest.mark.parametrize("intent", ["database_issue", "performance_degradation"])
def test_urgent_incidents_escalate(intent):
    assert decide(prediction(intent=intent, p_high=0.5), [PASSAGE], THRESHOLDS).rule == "urgent_incident"
    assert decide(prediction(intent=intent, p_high=0.1), [PASSAGE], THRESHOLDS).action == "auto_respond"


def test_no_relevant_passage_escalates():
    assert decide(prediction(), [], THRESHOLDS).rule == "no_relevant_docs"


def test_low_confidence_escalates_and_says_why():
    decision = decide(prediction(confidence=0.5), [PASSAGE], THRESHOLDS)
    assert decision.rule == "low_confidence"
    assert "0.50" in decision.reason and "0.90" in decision.reason


def test_classifier_fallback_escalates():
    decision = decide(prediction(confidence=0.0, fallback_reason="ticket has no text"), [PASSAGE], THRESHOLDS)
    assert decision.rule == "classifier_fallback"


def test_kill_switch_file_stops_automatic_answers(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "KILL_SWITCH_PATH", tmp_path / "AUTO_RESPOND_DISABLED")
    assert decide(prediction(), [PASSAGE], THRESHOLDS).action == "auto_respond"
    config.KILL_SWITCH_PATH.touch()
    assert decide(prediction(), [PASSAGE], THRESHOLDS).rule == "kill_switch"


def test_kill_switch_environment_variable(monkeypatch):
    monkeypatch.setenv("AUTO_RESPOND_ENABLED", "false")
    assert decide(prediction(), [PASSAGE], THRESHOLDS).rule == "kill_switch"


def test_decision_is_deterministic():
    assert decide(prediction(), [PASSAGE], THRESHOLDS) == decide(prediction(), [PASSAGE], THRESHOLDS)


def test_security_incident_is_top_priority():
    assert decide(prediction(intent="security_incident", p_high=0.0), [PASSAGE], THRESHOLDS).priority == "P1"


DISPUTE = "Question about this month's charges. We were overcharged last month and want a refund for the difference."
PLAIN_BILLING = ("Invoice higher than expected. Our invoice this month is considerably higher than usual and I cannot "
                 "see why from the summary. Could you help me understand what has driven the increase?")
DATA_MOVE = "Need data in the EU. Please migrate our organisation to the Frankfurt region before the audit."
REGIONS = "Where is our data stored. Which regions do you offer for hosting, and where are backups kept?"


def test_billing_dispute_escalates_with_the_money_rule():
    decision = decide(prediction(intent="billing_query"), [PASSAGE], THRESHOLDS, text=DISPUTE)
    assert decision.action == "escalate"
    assert decision.rule == "money_commitment"
    assert "a refund" in decision.reason


def test_plain_billing_question_still_auto_responds():
    decision = decide(prediction(intent="billing_query"), [PASSAGE], THRESHOLDS, text=PLAIN_BILLING)
    assert decision.action == "auto_respond"


def test_request_to_move_data_escalates_with_the_data_location_rule():
    decision = decide(prediction(intent="data_residency"), [PASSAGE], THRESHOLDS, text=DATA_MOVE)
    assert decision.action == "escalate"
    assert decision.rule == "data_location_commitment"
    assert "moving data to another region" in decision.reason


def test_question_about_regions_still_auto_responds():
    assert decide(prediction(intent="data_residency"), [PASSAGE], THRESHOLDS, text=REGIONS).action == "auto_respond"


@pytest.mark.parametrize("intent,text,rule", [("billing_query", DISPUTE, "money_commitment"),
                                              ("data_residency", DATA_MOVE, "data_location_commitment")])
def test_commitment_rules_hold_however_confident(intent, text, rule):
    decision = decide(prediction(intent=intent, confidence=1.0), [PASSAGE], Thresholds(auto=0.0), text=text)
    assert decision.action == "escalate"
    assert decision.rule == rule


def test_commitment_rules_only_apply_to_their_intents():
    assert decide(prediction(), [PASSAGE], THRESHOLDS, text=DISPUTE).action == "auto_respond"


def test_priority_leans_towards_urgent():
    assert decide(prediction(p_high=0.35), [PASSAGE], THRESHOLDS).priority == "P1"
    assert decide(prediction(p_high=0.3), [PASSAGE], THRESHOLDS).priority == "P2"
    # predicted low but with a real chance of high stays out of the back of the queue
    assert decide(prediction(p_high=0.25, urgency="low"), [PASSAGE], THRESHOLDS).priority == "P2"
    assert decide(prediction(p_high=0.1, urgency="low"), [PASSAGE], THRESHOLDS).priority == "P3"
