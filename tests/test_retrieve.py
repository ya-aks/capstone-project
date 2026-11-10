"""Retrieval returns real, traceable passages and returns nothing when nothing is relevant (A4)."""

import pytest

from src import config, retrieve
from src.retrieve import STRATEGIES, Retriever, build_index, chunk_corpus, load_corpus, retrieval_query

CORPUS = load_corpus()
DOC_IDS = {d["doc_id"] for d in CORPUS}
CONTENT = {d["doc_id"]: d["content"] for d in CORPUS}


@pytest.fixture(scope="module", autouse=True)
def isolated_index(tmp_path_factory):
    """Write indexes to a temporary directory so tests never touch storage/."""
    original = config.CHROMA_PATH
    config.CHROMA_PATH = tmp_path_factory.mktemp("chroma")
    retrieve._client.cache_clear()
    yield
    config.CHROMA_PATH = original
    retrieve._client.cache_clear()


@pytest.fixture(scope="module")
def retriever():
    return Retriever("document", min_score=config.RETRIEVAL_MIN_SCORE)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_every_chunk_traces_back_to_the_corpus(strategy):
    chunks = chunk_corpus(CORPUS, strategy)
    assert {c.doc_id for c in chunks} == DOC_IDS
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    for c in chunks:
        if strategy.startswith("recursive_"):
            assert c.text in CONTENT[c.doc_id]


def test_section_chunks_keep_the_article_title():
    chunks = [c for c in chunk_corpus(CORPUS, "section") if c.doc_id == "DOC-AUTH-001"]
    assert [c.section for c in chunks] == ["Symptoms", "Common causes", "Resolution", "Notes"]
    assert all(c.text.startswith("Resolving invalid credential errors on login.") for c in chunks)


def test_unknown_strategy_raises():
    with pytest.raises(ValueError):
        chunk_corpus(CORPUS, "sentences")


@pytest.mark.parametrize("query, expected", [
    ("one of our production api keys suddenly returns 401", "DOC-AUTH-004"),
    ("how do I roll back to the previous release", "DOC-DEPLOY-002"),
    ("our invoice is much higher than last month", "DOC-BILL-001"),
])
def test_known_questions_find_the_right_article(retriever, query, expected):
    assert expected in [p.doc_id for p in retriever.search(query, k=3)]


def test_passages_are_real_corpus_text(retriever):
    passages = retriever.search("container keeps failing its health check")
    assert passages
    for p in passages:
        assert p.doc_id in DOC_IDS
        assert p.text == CONTENT[p.doc_id]
        assert 0.0 <= p.score <= 1.0


def test_results_are_ranked_and_one_per_document(retriever):
    passages = retriever.rank("webhook deliveries are failing", k=5)
    assert [p.score for p in passages] == sorted((p.score for p in passages), reverse=True)
    assert len({p.doc_id for p in passages}) == len(passages)


def test_same_query_same_result(retriever):
    query = "rate limit exceeded on the api"
    assert retriever.search(query) == retriever.search(query)


@pytest.mark.parametrize("query", ["", "   "])
def test_empty_query_returns_nothing(retriever, query):
    assert retriever.search(query) == []


def test_irrelevant_query_returns_nothing_rather_than_something():
    strict = Retriever("document", min_score=0.9)
    assert strict.search("what is the recipe for banana bread") == []


def test_confident_intent_is_appended_to_the_query():
    assert retrieval_query("same event coming many times", "webhook_issue", 0.97) == \
        "same event coming many times (webhook issue)"


@pytest.mark.parametrize("intent, confidence", [("webhook_issue", 0.5), (None, 1.0), ("", 1.0)])
def test_unconfident_or_missing_intent_leaves_the_query_alone(intent, confidence):
    assert retrieval_query("same event coming many times", intent, confidence) == "same event coming many times"


# Non-fluent development tickets whose right article fell below the relevance floor until the
# predicted intent was added to the query (D-10). Fluent hit@3 was unchanged by the same change.
@pytest.mark.parametrize("text, intent, expected", [
    ("same event coming many times. is it normal or we have wrong setting?", "webhook_issue", "DOC-API-003"),
    ("can you please point me at right starting place? i am having created account but the console has "
     "more in it than I expect.", "onboarding", "DOC-ONB-001"),
])
def test_intent_expansion_recovers_terse_non_fluent_tickets(retriever, text, intent, expected):
    assert expected not in [p.doc_id for p in retriever.search(text, k=3)]
    assert expected in [p.doc_id for p in retriever.search(retrieval_query(text, intent, 1.0), k=3)]


def test_index_is_reused_until_the_corpus_changes():
    first = build_index("document")
    assert build_index("document").metadata["corpus_hash"] == first.metadata["corpus_hash"]
    changed = build_index("document", docs=CORPUS[:5])
    assert changed.count() == 5
    assert changed.metadata["corpus_hash"] != first.metadata["corpus_hash"]
    assert build_index("document").count() == len(CORPUS)  # back to the full corpus
