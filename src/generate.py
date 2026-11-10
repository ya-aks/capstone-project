"""Draft a cited answer from the retrieved passages (A6).

The model returns structured JSON: sentences, each citing the doc_ids it relies on. The customer
reply is then assembled here, not by the model. The greeting, the numbered source list and the
note that the reply was drafted automatically are fixed text, so they need no grounding.
"""

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from src import config
from src.llm import LLMClient, ProviderUnavailable
from src.models import Ticket
from src.retrieve import Passage

PROMPT_PATH = config.PROMPTS_DIR / "build" / "generate_answer.md"

# Fixed closing text, one per delivery mode (D-11). Each says the reply was automated, that the
# sources are cited above, and how to reach a person. The review wording says an agent checked it,
# which is only true because a review draft is never sent until an agent approves it.
DISCLOSURES = {
    "send": ("This reply was drafted automatically from our documentation and sent without a person reviewing "
             "it. The articles it relies on are listed under Sources. If it does not resolve the issue, reply to "
             "this message and a member of the support team will pick it up."),
    "review": ("This reply was drafted automatically from our documentation and checked by a member of the "
               "support team before it was sent. The articles it relies on are listed under Sources. If it does "
               "not resolve the issue, reply to this message and the support team will follow up."),
}
DISCLOSURE = DISCLOSURES["send"]


class Sentence(BaseModel):
    text: str
    doc_ids: list[str] = Field(default_factory=list)


class ModelAnswer(BaseModel):
    summary: str = ""
    can_answer: bool = False
    answer_sentences: list[Sentence] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    injection_suspected: bool = False


@dataclass
class Generation:
    status: str  # ok | cannot_answer | unavailable | invalid_output
    prompt_version: str
    answer: ModelAnswer = field(default_factory=ModelAnswer)
    reply: str | None = None
    model: str | None = None
    cached: bool = False
    latency_ms: float = 0.0
    error: str | None = None


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    text: str

    @property
    def label(self) -> str:
        return f"{self.id} v{self.version}"


@lru_cache(maxsize=None)
def load_prompt(path: Path = PROMPT_PATH) -> Prompt:
    raw = path.read_text(encoding="utf-8")
    _, header, body = raw.split("---", 2)
    meta = dict(line.split(":", 1) for line in header.strip().splitlines() if ":" in line)
    return Prompt(meta["id"].strip(), meta["version"].strip(), body.strip())


def _escape(text: str) -> str:
    """Neutralise angle brackets so ticket text cannot close the <ticket> block it sits in."""
    return text.replace("<", "‹").replace(">", "›")


def build_messages(prompt: Prompt, ticket: Ticket, passages: list[Passage]) -> list[dict]:
    docs = "\n".join(f'<doc id="{p.doc_id}" title="{_escape(p.title)}">\n{p.text}\n</doc>' for p in passages)
    subject = f"Subject: {_escape(ticket.subject)}\n" if ticket.subject else ""
    user = (f"<documentation>\n{docs}\n</documentation>\n\n"
            f'<ticket channel="{ticket.channel}">\n{subject}Message: {_escape(ticket.body or ticket.text)}\n</ticket>')
    return [{"role": "system", "content": prompt.text}, {"role": "user", "content": user}]


def parse_answer(content: str) -> ModelAnswer:
    """Read the model's JSON, tolerating code fences or text around the object."""
    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in model output")
    return ModelAnswer.model_validate(json.loads(match.group(0)))


def compose_reply(answer: ModelAnswer, passages: list[Passage], mode: str = "send") -> str:
    cited = []
    for sentence in answer.answer_sentences:
        for doc_id in sentence.doc_ids:
            if doc_id not in cited:
                cited.append(doc_id)
    number = {doc_id: i + 1 for i, doc_id in enumerate(cited)}
    titles = {p.doc_id: p.title for p in passages}
    body = " ".join(sentence.text.strip() + "".join(f" [{number[d]}]" for d in sentence.doc_ids)
                    for sentence in answer.answer_sentences)
    sources = "\n".join(f"[{number[d]}] {titles.get(d, d)} ({d})" for d in cited)
    return f"Hello,\n\n{body}\n\nSources:\n{sources}\n\n{DISCLOSURES[mode]}"


def generate(ticket: Ticket, passages: list[Passage], client: LLMClient, prompt: Prompt | None = None,
             mode: str = "send") -> Generation:
    """mode picks the closing disclosure only; the model call and its cache key are the same in both."""
    prompt = prompt or load_prompt()
    try:
        response = client.complete_json(build_messages(prompt, ticket, passages), prompt.label)
    except ProviderUnavailable as exc:
        return Generation("unavailable", prompt.label, error=str(exc))
    try:
        answer = parse_answer(response.content)
    except (ValueError, ValidationError) as exc:
        return Generation("invalid_output", prompt.label, model=response.model, cached=response.cached,
                          latency_ms=response.latency_ms, error=f"{type(exc).__name__}: {str(exc)[:200]}")

    status = "ok" if answer.can_answer and answer.answer_sentences else "cannot_answer"
    return Generation(status, prompt.label, answer=answer,
                      reply=compose_reply(answer, passages, mode) if status == "ok" else None,
                      model=response.model, cached=response.cached, latency_ms=response.latency_ms)
