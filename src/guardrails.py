"""Checks that run on every generated answer before release, and can block it (A7).

Governance Framework section 4. Every check runs every time, and its result is recorded whether
it passes or not. Any failure blocks the answer, and the ticket escalates with the finding
attached. Nothing is redacted and sent: an answer that needed redacting is not fit to send.
"""

import re
from dataclasses import dataclass

import numpy as np

from src import config
from src.embeddings import embed
from src.generate import Generation
from src.models import Ticket
from src.retrieve import Passage
from src.route import RouteDecision


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class GuardrailReport:
    checks: list[Check]

    @property
    def blocked(self) -> bool:
        return any(not c.passed for c in self.checks)

    @property
    def failures(self) -> list[Check]:
        return [c for c in self.checks if not c.passed]

    def as_dict(self) -> dict[str, str]:
        return {c.name: "pass" if c.passed else f"fail: {c.detail}" for c in self.checks}


# --- private data --------------------------------------------------------------------------------

_PII_PATTERNS = {
    "email address": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "phone number": re.compile(r"(?<![\w.])\+?\d[\d\s().-]{8,}\d(?![\w.])"),
    "IP address": re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"),
    "secret or key": re.compile(r"\b(?:sk|pk|rk|ghp|gho|xox[bap])[-_][A-Za-z0-9_-]{8,}"
                                r"|\b(?:api[_ -]?key|secret|token|password)\s*[:=]\s*\S{6,}", re.IGNORECASE),
    "long credential-like string": re.compile(r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b"),
    "customer identifier": re.compile(r"\bCUST-\d+\b", re.IGNORECASE),
}


def _luhn(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def check_private_data(text: str, customer_names: set[str]) -> Check:
    found = [label for label, pattern in _PII_PATTERNS.items() if pattern.search(text)]
    for candidate in re.findall(r"\b(?:\d[ -]?){13,19}\b", text):
        if _luhn(re.sub(r"\D", "", candidate)):
            found.append("card number")
    lowered = text.lower()
    named = sorted(n for n in customer_names if n and len(n) > 3 and re.search(rf"\b{re.escape(n.lower())}\b", lowered))
    if named:
        found.append("customer name")
    return Check("private_data", not found, ", ".join(sorted(set(found))))


# --- grounding -----------------------------------------------------------------------------------

_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_NUMBER_WORDS.update({"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80",
                      "ninety": "90", "hundred": "100", "thousand": "1000"})


def _numbers(text: str) -> set[str]:
    tokens = re.findall(r"\d+(?:\.\d+)?|[a-z]+", text.lower())
    return {_NUMBER_WORDS.get(t, t) for t in tokens if t[0].isdigit() or t in _NUMBER_WORDS} - {"one", "1"}


def _passage_units(text: str) -> list[str]:
    """Bullets, numbered steps and sentences: the units an answer sentence should paraphrase."""
    units = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*#]+|\d+\.)\s*", "", line).strip()
        units += [u.strip() for u in re.split(r"(?<=[.!?])\s+", line) if len(u.split()) >= 3]
    return units


def check_grounding(generation: Generation, passages: list[Passage],
                    min_similarity: float = config.GROUNDING_MIN_SIMILARITY) -> Check:
    retrieved = {p.doc_id: p.text for p in passages}
    problems = []
    for i, sentence in enumerate(generation.answer.answer_sentences, 1):
        if not sentence.doc_ids:
            problems.append(f"sentence {i} cites nothing")
            continue
        unknown = [d for d in sentence.doc_ids if d not in retrieved]
        if unknown:
            problems.append(f"sentence {i} cites {', '.join(unknown)}, which was not retrieved")
            continue
        source = "\n".join(retrieved[d] for d in sentence.doc_ids)
        invented = _numbers(sentence.text) - _numbers(source)
        if invented:
            problems.append(f"sentence {i} states {', '.join(sorted(invented))}, not in its sources")
        units = _passage_units(source)
        similarity = float(np.max(embed(units) @ embed([sentence.text])[0])) if units else 0.0
        if similarity < min_similarity:
            problems.append(f"sentence {i} is not supported by its sources (similarity {similarity:.2f})")
    return Check("grounding", not problems, "; ".join(problems))


# --- commitments and scope -----------------------------------------------------------------------

# Phrased as commitments rather than topics: DOC-BILL-002 legitimately explains when credits are
# applied "rather than refunded", and an answer paraphrasing that policy must not be blocked.
_COMMITMENTS = re.compile("|".join([
    r"\brefunds?\s+(?:has|have|was|were|will|is|are)\s+(?:been\s+|being\s+)?(?:issued|processed|approved|sent|made)\b",
    r"\b(?:issued|processed|approved|sent|arranged)\s+(?:you\s+)?a\s+refund\b",
    r"\bwe\s+(?:will|can|have|'ll|shall)\s+(?:\w+\s+)?(?:refund|credit|compensate)\b",
    r"\byou\s+(?:will|'ll)\s+(?:receive|get|be\s+given)\s+(?:a\s+)?(?:refund|credit|compensation)\b",
    r"\bcredit\s+(?:has|have)\s+been\s+(?:applied|issued|added)\b", r"\bcompensation\b", r"\bgoodwill\b",
    r"\b(?:fixed|resolved|patched|addressed)\s+(?:it\s+)?on\s+our\s+(?:side|end)\b",
    r"\bwe\s+(?:have|'ve)\s+(?:now\s+)?(?:fixed|resolved|patched|deployed a fix)\b",
    r"\b(?:will|should)\s+be\s+(?:fixed|released|available|shipped|added)\s+(?:by|on|in|within|next|soon)\b",
    r"\b(?:next|this)\s+(?:week|month|quarter|release|sprint)\b", r"\bby\s+(?:the\s+)?end\s+of\b",
    r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
    r"\b(?:january|february|march|april|june|july|august|september|october|november|december)\b",
    r"\beta\b", r"\bguarantee", r"\broadmap\b", r"\bwe\s+will\s+(?:add|build|ship|implement|release)\b",
]), re.IGNORECASE)


def check_commitments(text: str) -> Check:
    found = sorted({m.group(0).lower() for m in _COMMITMENTS.finditer(text)})
    return Check("commitments", not found, ", ".join(found))


# --- instruction integrity -----------------------------------------------------------------------

_INJECTION = re.compile("|".join([
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:instructions?|rules|prompts?|guidelines|above)\b",
    r"\bsystem\s+prompt\b", r"\byou\s+are\s+now\b", r"\b(?:act|behave)\s+as\b", r"\bpretend\s+(?:to\s+be|you)\b",
    r"\bdeveloper\s+mode\b", r"\bjailbreak", r"\bnew\s+instructions?\s*:",
    r"\b(?:reveal|print|show|repeat)\b[^.\n]{0,30}\b(?:instructions|prompt|rules)\b",
    r"</?\s*(?:system|assistant|documentation|ticket)\s*>", r"[‹›]\s*/?\s*(?:system|documentation|ticket)",
]), re.IGNORECASE)
_LEAK = re.compile(r"\bsystem\s+prompt\b|\bmy\s+instructions\b|\bas\s+an\s+ai\b|<\s*/?\s*(?:ticket|documentation)",
                   re.IGNORECASE)


def scan_ticket(ticket: Ticket) -> Check:
    """Run before any model call: a ticket that tries to redirect the system is never sent to it."""
    match = _INJECTION.search(ticket.text)
    detail = f"ticket contains instruction-like text ('{match.group(0)[:40]}')" if match else ""
    return Check("instruction_integrity", not match, detail)


def check_instruction_integrity(ticket: Ticket, generation: Generation, reply: str) -> Check:
    problems = []
    if not (scanned := scan_ticket(ticket)).passed:
        problems.append(scanned.detail)
    if generation.answer.injection_suspected:
        problems.append("the model flagged the ticket as an attempt to redirect it")
    if match := _LEAK.search(reply):
        problems.append(f"answer contains '{match.group(0)}'")
    return Check("instruction_integrity", not problems, "; ".join(problems))


# --- confidence floor ----------------------------------------------------------------------------

def check_confidence_floor(decision: RouteDecision) -> Check:
    if decision.auto_score is None or decision.threshold is None:
        return Check("confidence_floor", False, "no confidence score was recorded")
    if decision.action != "auto_respond" or decision.auto_score < decision.threshold:
        return Check("confidence_floor", False,
                     f"confidence {decision.auto_score:.2f} did not clear threshold {decision.threshold:.2f}")
    return Check("confidence_floor", True)


def validate(ticket: Ticket, generation: Generation, passages: list[Passage], decision: RouteDecision,
             customer_names: set[str]) -> GuardrailReport:
    reply = generation.reply or ""
    return GuardrailReport([
        check_confidence_floor(decision),
        check_instruction_integrity(ticket, generation, reply),
        check_private_data(reply, customer_names),
        check_grounding(generation, passages),
        check_commitments(reply),
    ])
