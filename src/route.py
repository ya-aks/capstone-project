"""The escalation decision (A5): deterministic, threshold-based, and explained in plain language.

Rules run in a fixed order and the first that applies decides. Policy rules come before any
confidence check, so a confident prediction can never talk the system into answering something
it must not answer.
"""

import os
import re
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
# Commitment rules from stakeholder discovery (docs/decisions.md D-08). The tier-two engineer asked
# that nothing automated make commitments about money, or about where data lives. The labels do
# not mark these as must-not, so these rules deliberately override them. Each rule is a list of
# (what a support manager reads, pattern) pairs, matched on the ticket's subject and body.
# "Why is my invoice higher" and "a charge I do not recognise, please explain it" are questions,
# not disputes: they still auto-answer, and generation cannot promise a credit (grounding).
COMMITMENT_RULES = {
    "money_commitment": {
        "intents": {"billing_query", "quota_or_overage"},
        "reason": "this is a billing dispute or asks for a commitment about money ({what}); "
                  "a person must decide anything that touches what the customer pays",
        "patterns": [
            ("a refund", r"\brefund"),
            ("a dispute", r"\bdisput"),
            ("a chargeback", r"\bcharge\s?backs?\b"),
            ("an overcharge", r"\bover\s?charg|\bdouble[- ]charg|\bcharged\s+(?:us\s+)?twice\b"),
            ("a charge said to be wrong", r"\b(?:wrong(?:ly)?|incorrect(?:ly)?|unfair(?:ly)?|mistaken(?:ly)?)\s+"
                                          r"(?:charg|bill|invoic)"),
            ("a credit, discount or waiver", r"\bcredit(?!\s*card)|\bdiscount|\bwaive|\bcompensat|\breimburs"
                                             r"|\bmoney back\b"),
            ("a contract or price change", r"\bcontract|\brenegotiat|\b(?:price|pricing|rate)\s+"
                                           r"(?:change|increase|match|lock)"),
            ("a cancellation", r"\bcancel(?:l?ing|l?ed|lation)?\s+(?:our|my|the)\s+"
                               r"(?:plan|subscription|account|contract)"),
        ],
    },
    "data_location_commitment": {
        "intents": {"data_residency"},
        "reason": "this asks for a commitment or a change about where data is held ({what}); "
                  "a wrong answer here is a compliance problem, so a person must answer",
        "patterns": [
            ("written confirmation", r"\b(?:written|signed)\s+(?:confirmation|statement|assurance)|\bin writing\b"
                                     r"|\bconfirm\w*\b[^.?!]*\bwriting\b"),
            ("a contract or legal requirement", r"\bcontract|\blegal|\blaw\b|\blaws\b|\bgdpr\b|\bregulat|\bdpa\b"
                                                r"|\bdata processing agreement|\bsovereign"),
            ("a guarantee", r"\bguarant|\bpromis|\bcommit(?:ment)?\b"),
            ("a requirement that data stay in a region",
             r"\b(?:remain|stay|kept|keep|reside|be stored)\s+(?:with)?in\b|\bmust not leave\b|\bnever leave\b"),
            ("moving data to another region", r"\b(?:move|moving|migrat\w*|transfer\w*|relocat\w*|switch\w*|chang\w*)"
                                              r"\b[^.?!]*\bregion"),
        ],
    },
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
    # urgency is weakly predicted (see docs/classifier_report.md), so lean towards urgent: out of
    # fold, P1 at 0.35 holds 53% of high tickets (0.40: 48%), and the P3 guard cuts high tickets
    # left at the back of the queue from 12 to 3 of 146 (D-09)
    p_high = prediction.urgency_proba.get("high", 1.0)
    if prediction.intent == "security_incident" or p_high >= 0.35:
        return "P1"
    return "P3" if prediction.urgency == "low" and p_high < 0.2 else "P2"


def commitment_rule(intent: str, text: str) -> tuple[str, str] | None:
    """The first commitment rule this ticket triggers, as (rule name, plain-language reason), or None.

    Keyword matching, not a model: the same ticket always gets the same answer, and the reason
    names what was found so a support manager can check it.
    """
    lowered = (text or "").lower()
    for name, rule in COMMITMENT_RULES.items():
        if intent not in rule["intents"]:
            continue
        for what, pattern in rule["patterns"]:
            if re.search(pattern, lowered):
                return name, rule["reason"].format(what=what)
    return None


def decide(prediction: Prediction, passages: list[Passage], thresholds: Thresholds = Thresholds(),
           text: str = "") -> RouteDecision:
    """Route one ticket. `text` is the ticket's subject and body, read only by the commitment rules."""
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
    if commitment := commitment_rule(prediction.intent, text):
        return escalate(*commitment)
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
