from evaluation.judge import grounding_messages, reply_sentences
from src.generate import load_prompt
from src import config

REPLY = ("Hello,\n\nCheck the key's status on the API keys page. [1] Rotate it without downtime. [1] [2]\n\n"
         "Sources:\n[1] API keys (DOC-AUTH-004)\n\nThis reply was drafted automatically.")


def test_reply_sentences_are_the_cited_lines_only():
    assert reply_sentences(REPLY) == ["Hello,\n\nCheck the key's status on the API keys page. [1]".split("\n\n")[1],
                                      "Rotate it without downtime. [1] [2]"]


def test_grounding_prompt_numbers_sentences_and_delimits_data():
    prompt = load_prompt(config.PROMPTS_DIR / "evaluation" / "judge_grounding.md")
    messages, n = grounding_messages(prompt, REPLY, {"DOC-AUTH-004": "<b>article</b>"}, ["DOC-AUTH-004", "DOC-X"])
    assert n == 2 and prompt.id == "PR-EVAL-01"
    user = messages[1]["content"]
    assert "1. Check" in user and "2. Rotate" in user
    assert '<article id="DOC-AUTH-004">' in user and "DOC-X" not in user
