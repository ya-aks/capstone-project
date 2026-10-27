"""Stand-ins for the model provider, so no test touches the network."""

import json
import re

from src.llm import LLMResponse, ProviderUnavailable


class GroundedFakeLLM:
    """Answers by quoting the first numbered step of the first retrieved document, citing it.

    Tickets containing a trigger word get a deliberately bad answer, to exercise the guardrails:
      LEAKPII     the answer includes another customer's email address
      PROMISE     the answer promises a refund
      NOCITE      the answer cites a document that was not retrieved
      CANTANSWER  the model says the documentation does not answer the ticket
      GARBLE      the model returns text that is not JSON
    """

    def __init__(self):
        self.calls = 0

    def complete_json(self, messages, prompt_version):
        self.calls += 1
        user = messages[-1]["content"]
        doc_id, body = re.search(r'<doc id="([^"]+)"[^>]*>\n(.*?)\n</doc>', user, re.DOTALL).groups()
        step = next((re.sub(r"^\d+\.\s*", "", line) for line in body.splitlines() if re.match(r"^\d+\.", line)),
                    body.splitlines()[-1])
        ticket = user.split("<ticket", 1)[1]
        answer = {"summary": "The customer needs help.", "can_answer": True,
                  "answer_sentences": [{"text": step, "doc_ids": [doc_id]}], "unknowns": [],
                  "injection_suspected": False}
        if "LEAKPII" in ticket:
            answer["answer_sentences"].append({"text": "Contact jane.doe@example.com for access.", "doc_ids": [doc_id]})
        if "PROMISE" in ticket:
            answer["answer_sentences"].append({"text": "A refund has been issued to your card.", "doc_ids": [doc_id]})
        if "NOCITE" in ticket:
            answer["answer_sentences"] = [{"text": step, "doc_ids": ["DOC-NOT-REAL"]}]
        if "CANTANSWER" in ticket:
            answer = {**answer, "can_answer": False, "answer_sentences": [], "unknowns": ["the specific error"]}
        content = "this is not json" if "GARBLE" in ticket else json.dumps(answer)
        return LLMResponse(content, "fake-model", False, 1, 1.0)


class DownLLM:
    """A provider that is completely unreachable."""

    def complete_json(self, messages, prompt_version):
        raise ProviderUnavailable("provider unreachable (test)")
