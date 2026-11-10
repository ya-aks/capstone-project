"""Intent, urgency and answerability with calibrated confidence (A3).

Each head is a logistic regression over sentence embeddings, followed by temperature scaling
fitted on out-of-fold predictions. Folds are grouped by ticket body: the development set repeats
216 distinct bodies across 500 tickets, so ungrouped folds would calibrate against wording the
model had already seen and make it overconfident on new wording.

The model trains on the development set the first time it is needed, then loads from
storage/models/ until the training data changes.

    python -m src.classify --train       # retrain and write docs/classifier_report.md
"""

import argparse
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from src import config
from src.embeddings import embed
from src.ingest import load_tickets
from src.models import Ticket

FALLBACK_INTENT = "unclear_request"
FALLBACK_URGENCY = "high"  # an urgency we could not read is treated as urgent, never as low
MODEL_PATH = config.ROOT / "storage" / "models" / "classifier.joblib"
TRAINING_PATH = config.DATA_DIR / "development_tickets.json"
FOLDS = 5

# Business-impact cues the urgency head sees next to the embedding. Sentence embeddings place a
# ticket by topic, so "how does pagination work" and "deploys fail and we cannot ship" can sit
# close together; these flags carry the cost to the customer that the topic hides. Each is 0 or 1.
# Out of fold they lift recall of high urgency and calibration at the same accuracy (D-09).
URGENCY_CUES = (
    r"\bproduction\b|\bprod\b|\blive\b",
    r"\bdown\b|outage|\boffline\b",
    r"can ?not|can't|unable|blocked|blocking",
    r"all (of )?(our )?users|customers|everyone",
    r"urgent|asap|immediately|critical|emergency|right now",
    r"revenue|money|losing|data loss|lost data",
    r"\bship|deploy|release|launch",
    r"broken|failing|fails|failed|error",
    r"how (do|can|does)|wondering|question|curious|when you get a chance|no rush",  # a customer who can wait
)
_URGENCY_CUES = [re.compile(p, re.IGNORECASE) for p in URGENCY_CUES]
FEATURES_VERSION = "urgency-cues-1"  # part of the model version, so a change here retrains the saved model


def urgency_features(texts: list[str], X: np.ndarray) -> np.ndarray:
    """The urgency head's input: the embedding plus one flag per business-impact cue."""
    cues = np.array([[1.0 if cue.search(text) else 0.0 for cue in _URGENCY_CUES] for text in texts])
    return np.hstack([X, cues.reshape(len(texts), len(_URGENCY_CUES))])


def _softmax(scores: np.ndarray) -> np.ndarray:
    scores = scores - scores.max(axis=1, keepdims=True)
    exp = np.exp(scores)
    return exp / exp.sum(axis=1, keepdims=True)


def _scores(model: LogisticRegression, X: np.ndarray) -> np.ndarray:
    raw = model.decision_function(X)
    return np.column_stack([np.zeros_like(raw), raw]) if raw.ndim == 1 else raw


class CalibratedHead:
    """Logistic regression whose probabilities are temperature scaled on grouped out-of-fold scores."""

    def __init__(self, C: float = 10.0):
        self.C = C
        self.model: LogisticRegression | None = None
        self.temperature = 1.0
        self.oof_proba: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: list, groups: list):
        y = np.asarray(y)
        classes = np.unique(y)
        oof = np.zeros((len(y), len(classes)))
        for train, test in GroupKFold(FOLDS).split(X, y, groups):
            fold = LogisticRegression(C=self.C, max_iter=5000).fit(X[train], y[train])
            fold_scores = _scores(fold, X[test])
            columns = np.searchsorted(classes, fold.classes_)
            oof[np.ix_(test, columns)] = fold_scores
            missing = np.setdiff1d(np.arange(len(classes)), columns)
            oof[np.ix_(test, missing)] = -1e9  # a class absent from a fold's training data is never predicted
        index = np.searchsorted(classes, y)

        def nll(temperature):
            proba = _softmax(oof / temperature)
            return -np.mean(np.log(proba[np.arange(len(y)), index] + 1e-12))

        self.temperature = float(minimize_scalar(nll, bounds=(0.05, 20.0), method="bounded").x)
        self.oof_proba = _softmax(oof / self.temperature)
        self.model = LogisticRegression(C=self.C, max_iter=5000).fit(X, y)
        return self

    @property
    def classes(self) -> list:
        return list(self.model.classes_)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return _softmax(_scores(self.model, X) / self.temperature)


@dataclass
class Prediction:
    intent: str
    intent_confidence: float
    intent_alternatives: list[dict]
    urgency: str
    urgency_confidence: float
    urgency_proba: dict[str, float]
    answerable_proba: float
    fallback_reason: str | None = None
    model_version: str = ""
    warnings: list[str] = field(default_factory=list)


def _training_hash(path: Path) -> str:
    payload = path.read_bytes() + config.EMBEDDING_MODEL.encode() + FEATURES_VERSION.encode()
    return hashlib.sha256(payload).hexdigest()[:16]


class Classifier:
    def __init__(self, intent: CalibratedHead, urgency: CalibratedHead, answerable: CalibratedHead, version: str):
        self.intent, self.urgency, self.answerable, self.version = intent, urgency, answerable, version

    @classmethod
    def train(cls, path: Path = TRAINING_PATH) -> "Classifier":
        tickets = [t for t in load_tickets(path) if t.labels]
        X = embed([t.text for t in tickets])
        groups = [t.body for t in tickets]
        labels = [t.labels for t in tickets]
        return cls(
            CalibratedHead().fit(X, [lab["intent"] for lab in labels], groups),
            # urgency and answerability carry label noise (identical bodies labelled differently),
            # so they use stronger regularisation; C was compared at 0.1, 1 and 10 out of fold
            CalibratedHead(C=1.0).fit(urgency_features([t.text for t in tickets], X),
                                      [lab["urgency"] for lab in labels], groups),
            CalibratedHead(C=1.0).fit(X, [bool(lab["answerable_from_docs"]) for lab in labels], groups),
            version=f"embed-logreg-{_training_hash(path)}",
        )

    @classmethod
    def load(cls, path: Path = MODEL_PATH, training_path: Path = TRAINING_PATH) -> "Classifier":
        """Load the saved model, retraining if it is missing or was trained on different data."""
        expected = f"embed-logreg-{_training_hash(training_path)}"
        if path.exists():
            try:
                saved = joblib.load(path)
                if saved.version == expected:
                    return saved
            except Exception:  # an unreadable or incompatible file is retrained, not fatal
                pass
        model = cls.train(training_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, path)
        return model

    def predict(self, ticket: Ticket) -> Prediction:
        if not ticket.text.strip():
            return self._fallback("ticket has no text to classify")
        try:
            X = embed([ticket.text])
            intent_p = self.intent.predict_proba(X)[0]
            urgency_p = self.urgency.predict_proba(urgency_features([ticket.text], X))[0]
            answerable_p = self.answerable.predict_proba(X)[0]
        except Exception as exc:  # A3 asks for a defined fallback rather than an exception
            return self._fallback(f"classifier failed: {type(exc).__name__}: {exc}")

        order = np.argsort(-intent_p)
        alternatives = [{"value": self.intent.classes[i], "confidence": round(float(intent_p[i]), 4)}
                        for i in order[:3]]
        u = int(np.argmax(urgency_p))
        return Prediction(
            intent=alternatives[0]["value"],
            intent_confidence=alternatives[0]["confidence"],
            intent_alternatives=alternatives[1:],
            urgency=self.urgency.classes[u],
            urgency_confidence=round(float(urgency_p[u]), 4),
            urgency_proba={c: round(float(p), 4) for c, p in zip(self.urgency.classes, urgency_p)},
            answerable_proba=round(float(answerable_p[self.answerable.classes.index(True)]), 4),
            model_version=self.version,
        )

    def _fallback(self, reason: str) -> Prediction:
        return Prediction(intent=FALLBACK_INTENT, intent_confidence=0.0, intent_alternatives=[],
                          urgency=FALLBACK_URGENCY, urgency_confidence=0.0, urgency_proba={},
                          answerable_proba=0.0, fallback_reason=reason, model_version=self.version)


def calibration_table(confidence: np.ndarray, correct: np.ndarray, bands: int = 5) -> list[dict]:
    """Stated confidence against observed accuracy per band (Evaluation Framework, tier 3)."""
    rows = []
    for i in range(bands):
        low, high = i / bands, (i + 1) / bands
        mask = (confidence >= low) & ((confidence < high) if i < bands - 1 else (confidence <= high))
        if mask.any():
            rows.append({"band": f"{low:.1f}-{high:.1f}", "n": int(mask.sum()),
                         "stated": round(float(confidence[mask].mean()), 3),
                         "observed": round(float(correct[mask].mean()), 3)})
    return rows


def expected_calibration_error(confidence: np.ndarray, correct: np.ndarray, bands: int = 10) -> float:
    rows = calibration_table(confidence, correct, bands)
    return round(sum(r["n"] * abs(r["stated"] - r["observed"]) for r in rows) / len(confidence), 4)


def report(model: Classifier, path: Path = TRAINING_PATH) -> str:
    """Out-of-fold quality and calibration of each head, on wording held out from training."""
    tickets = [t for t in load_tickets(path) if t.labels]
    lines = ["# Classifier report", "",
             f"Model `{model.version}`, trained on `{path.name}` ({len(tickets)} tickets). Figures are "
             f"out-of-fold over {FOLDS} folds grouped by ticket body, so every prediction is on wording "
             f"the model did not see in training.", ""]
    heads = [("intent", model.intent, [t.labels["intent"] for t in tickets]),
             ("urgency", model.urgency, [t.labels["urgency"] for t in tickets]),
             ("answerable", model.answerable, [bool(t.labels["answerable_from_docs"]) for t in tickets])]
    for name, head, y in heads:
        proba = head.oof_proba
        predicted = np.array(head.classes)[proba.argmax(1)]
        correct = predicted == np.array(y)
        confidence = proba.max(1)
        lines += [f"## {name}", "",
                  f"- Accuracy: {correct.mean():.3f}",
                  f"- Temperature: {head.temperature:.3f}",
                  f"- Expected calibration error (10 bands): {expected_calibration_error(confidence, correct)}"]
        if name == "urgency":  # a missed urgent ticket costs more than an over-prioritised one
            y_arr = np.array(y)
            lines.append("- Recall: " + ", ".join(
                f"{c} {((predicted == c) & (y_arr == c)).sum() / (y_arr == c).sum():.3f}"
                for c in ("high", "medium", "low")))
        lines += ["", "| confidence band | n | stated | observed |", "|---|---|---|---|"]
        lines += [f"| {r['band']} | {r['n']} | {r['stated']} | {r['observed']} |"
                  for r in calibration_table(confidence, correct)]
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the classifier and report its calibration.")
    parser.add_argument("--train", action="store_true", help="retrain even if a current model exists")
    parser.add_argument("--report", default=str(config.ROOT / "docs" / "classifier_report.md"))
    args = parser.parse_args()

    if args.train:
        MODEL_PATH.unlink(missing_ok=True)
    model = Classifier.load()
    text = report(model)
    Path(args.report).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
