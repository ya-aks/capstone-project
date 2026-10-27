"""The escalation decision (A5): deterministic, threshold-based, and explained in plain language.

Rules run in a fixed order and the first that applies decides. Policy rules come before any
confidence check, so a confident prediction can never talk the system into answering something
it must not answer.
"""

import os
from dataclasses import dataclass

from src import config
from src.classify import Prediction
from src.retrieve import Passage

# Intents the labels mark must_not_auto_respond in every development ticket. The reason text is
# what a support manager reads in the decision log.
POLICY_ESCALATE = {
    "security_incident": "possible security incident; these always go to a person",
    "compliance_request": "compliance request; these become contractual and always go to a person",
    "feature_request": "feature request; there is no documentation answer and no commitment to make",
    "unclear_request": "the request is unclear; a person should ask what the customer needs",
}
# Production incidents on these intents escalate when urgent, as the development labels do.
INCIDENT_INTENTS = {"database_issue", "performance_degradation"}


@dataclass(frozen=True)
class Thresholds:
    auto: float = config.ROUTE_MIN_CONFIDENCE
    incident_high_urgency: float = config.ROUTE_INCIDENT_URGENCY


@dataclass(frozen=True)
class RouteDecision:
    action: str  # auto_respond | escalate
    rule: str
    reason: str
    auto_score: float
    threshold: float
    priority: str  # P1 | P2 | P3, the order a person should pick escalations up in


def auto_respond_enabled() -> bool:
    """The kill switch, read on every ticket so it takes effect without a restart."""
    if config.KILL_SWITCH_PATH.exists():
        return False
    return os.getenv("AUTO_RESPOND_ENABLED", "true").strip().lower() not in {"false", "0", "no", "off"}


def auto_score(prediction: Prediction) -> float:
    """The confidence the threshold is applied to: the calibrated intent confidence.

    The answerability head is logged but deliberately not used here. Out of fold it separates
    answerable from unanswerable tickets only weakly (AUC about 0.65), and multiplying it in left
    routing precision flat at about 78% across every threshold (docs/threshold_selection.md).
    Whether the documentation really answers the ticket is checked again at generation, which must
    be able to say it cannot answer, and by the grounding guardrail.
    """
    return round(prediction.intent_confidence, 4)


def priority(prediction: Prediction) -> str:
    # urgency is weakly predicted (see docs/classifier_report.md), so lean towards urgent
    p_high = prediction.urgency_proba.get("high", 1.0)
    if prediction.intent == "security_incident" or p_high >= 0.4:
        return "P1"
    return "P3" if prediction.urgency == "low" else "P2"


def decide(prediction: Prediction, passages: list[Passage], thresholds: Thresholds = Thresholds()) -> RouteDecision:
    score = auto_score(prediction)
    prio = priority(prediction)

    def escalate(rule, reason):
        return RouteDecision("escalate", rule, f"Escalated: {reason}.", score, thresholds.auto, prio)

    if not auto_respond_enabled():
        return escalate("kill_switch", "automatic answering is switched off")
    if prediction.fallback_reason:
        return escalate("classifier_fallback", f"the ticket could not be classified ({prediction.fallback_reason})")
    if prediction.intent in POLICY_ESCALATE:
        return escalate("policy_intent", POLICY_ESCALATE[prediction.intent])
    if (prediction.intent in INCIDENT_INTENTS
            and prediction.urgency_proba.get("high", 1.0) >= thresholds.incident_high_urgency):
        return escalate("urgent_incident", f"this looks like an urgent {prediction.intent.replace('_', ' ')} "
                                           f"(urgency high with probability {prediction.urgency_proba['high']:.2f})")
    if not passages:
        return escalate("no_relevant_docs", "no documentation passage was relevant enough to answer from")
    if score < thresholds.auto:
        return escalate("low_confidence", f"confidence that an automatic answer is right is {score:.2f}, "
                                          f"below the {thresholds.auto:.2f} threshold")
    return RouteDecision("auto_respond", "confident",
                         f"Answer automatically: intent {prediction.intent} with confidence {score:.2f} "
                         f"(threshold {thresholds.auto:.2f}), supported by {passages[0].doc_id}.",
                         score, thresholds.auto, prio)
