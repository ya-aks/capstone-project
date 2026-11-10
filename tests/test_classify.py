"""Classification returns a class, a calibrated confidence and its alternatives, or a fallback (A3)."""

import numpy as np
import pytest

from src.classify import FALLBACK_INTENT, TRAINING_PATH, Classifier, expected_calibration_error
from src.ingest import load_tickets, normalise


@pytest.fixture(scope="module")
def model():
    return Classifier.load()


def test_prediction_has_class_confidence_and_alternatives(model):
    p = model.predict(normalise({"channel": "email", "body": "our invoice is much higher than last month"}))
    assert p.intent in model.intent.classes
    assert 0.0 <= p.intent_confidence <= 1.0
    assert len(p.intent_alternatives) == 2
    assert p.intent_confidence >= p.intent_alternatives[0]["confidence"] >= p.intent_alternatives[1]["confidence"]
    assert p.urgency in {"high", "medium", "low"}
    assert abs(sum(p.urgency_proba.values()) - 1.0) < 1e-3
    assert 0.0 <= p.answerable_proba <= 1.0


@pytest.mark.parametrize("body", ["", "   "])
def test_empty_ticket_gets_the_fallback(model, body):
    p = model.predict(normalise({"channel": "chat", "body": body}))
    assert p.intent == FALLBACK_INTENT
    assert p.intent_confidence == 0.0
    assert p.fallback_reason


def test_prediction_is_deterministic(model):
    ticket = normalise({"channel": "forum", "body": "webhooks stopped arriving after we rotated the secret"})
    assert model.predict(ticket) == model.predict(ticket)


def test_intent_is_accurate_and_calibrated_on_unseen_wording(model):
    """Governance condition: stated confidence within five points of observed accuracy."""
    y = np.array(model.intent.classes)[model.intent.oof_proba.argmax(1)]
    expected = np.array([t.labels["intent"] for t in load_tickets(TRAINING_PATH)])
    correct = y == expected
    assert correct.mean() >= 0.90
    assert expected_calibration_error(model.intent.oof_proba.max(1), correct) <= 0.05


def test_saved_model_is_reused(model):
    assert Classifier.load().version == model.version


def test_production_outage_is_high_urgency(model):
    """Ravi: a failing deployment that stops a customer shipping is a serious problem, not a queue slot."""
    p = model.predict(normalise({"channel": "chat", "subject": "Production down, cannot ship",
                                 "body": "Every deployment is failing and production is down for all our customers. "
                                         "We cannot ship and are losing revenue. This is urgent."}))
    assert p.urgency == "high"
    assert p.urgency_proba["high"] > p.urgency_proba["low"]


def test_how_to_question_is_not_high_urgency(model):
    p = model.predict(normalise({"channel": "forum", "body": "Just curious how pagination works on the list "
                                                             "endpoints, no rush."}))
    assert p.urgency != "high"


def test_urgency_head_is_deterministic_and_calibrated(model):
    ticket = normalise({"channel": "email", "body": "our deploys are blocked and the release is broken"})
    assert model.predict(ticket).urgency_proba == model.predict(ticket).urgency_proba
    y = np.array([t.labels["urgency"] for t in load_tickets(TRAINING_PATH)])
    proba = model.urgency.oof_proba
    predicted = np.array(model.urgency.classes)[proba.argmax(1)]
    assert expected_calibration_error(proba.max(1), predicted == y) <= 0.05
    high_recall = ((predicted == "high") & (y == "high")).sum() / (y == "high").sum()
    assert high_recall >= 0.5  # out of fold; the embedding-only head reached 0.479
