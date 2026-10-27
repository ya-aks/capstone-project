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
