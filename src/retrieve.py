"""Vector search over the documentation corpus (A4).

Every passage returned carries the doc_id and chunk_id it came from, so a citation can be
followed back to real text in documentation.json. Passages scoring below the relevance threshold
are dropped: returning nothing is a valid answer and tells routing to escalate.

    python -m src.retrieve --build                      # (re)build the index
    python -m src.retrieve --query "my deployment keeps dying"
"""

import argparse
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings

from src import config
from src.embeddings import embed

STRATEGIES = ("document", "section", "recursive_800", "recursive_400")
_SECTION = re.compile(r"^## (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    section: str
    text: str  # what is embedded and shown as the passage


@dataclass(frozen=True)
class Passage:
    doc_id: str
    chunk_id: str
    title: str
    section: str
    score: float
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


def load_corpus(path: Path = config.DOCS_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _split_sections(content: str) -> list[tuple[str, str]]:
    """Split an article on its '## ' headings. Text before the first heading is the preamble."""
    parts = _SECTION.split(content)
    sections = [("preamble", parts[0].strip())]
    sections += [(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts) - 1, 2)]
    return [(name, body) for name, body in sections if body]


def chunk_corpus(docs: list[dict], strategy: str) -> list[Chunk]:
    """Split the corpus into passages.

    document       one passage per article
    section        one passage per article section, headed with the article title so a
                   resolution list never loses the problem it belongs to
    recursive_N    the Setup Guide's character splitter at N characters, overlap 15%
    """
    chunks = []
    for doc in docs:
        doc_id, title, content = doc["doc_id"], doc["title"], doc["content"]
        if strategy == "document":
            chunks.append(Chunk(f"{doc_id}#0", doc_id, title, "all", content))
        elif strategy == "section":
            for i, (name, body) in enumerate(_split_sections(content)):
                if name == "preamble":
                    continue  # the title and applies-to line; the title already heads every section
                chunks.append(Chunk(f"{doc_id}#{i}", doc_id, title, name, f"{title}. {name}:\n{body}"))
        elif strategy.startswith("recursive_"):
            from langchain_text_splitters import RecursiveCharacterTextSplitter

            size = int(strategy.split("_")[1])
            splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=int(size * 0.15))
            for i, piece in enumerate(splitter.split_text(content)):
                chunks.append(Chunk(f"{doc_id}#{i}", doc_id, title, "fragment", piece))
        else:
            raise ValueError(f"unknown chunking strategy {strategy!r}; choose from {STRATEGIES}")
    return chunks


def _corpus_hash(chunks: list[Chunk]) -> str:
    payload = json.dumps([asdict(c) for c in chunks]) + config.EMBEDDING_MODEL
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


@lru_cache(maxsize=1)
def _client():
    return chromadb.PersistentClient(path=str(config.CHROMA_PATH), settings=Settings(anonymized_telemetry=False))


def build_index(strategy: str = config.CHUNKING_STRATEGY, docs: list[dict] | None = None, force: bool = False):
    """Return the collection for a strategy, embedding the corpus only if it changed."""
    chunks = chunk_corpus(docs if docs is not None else load_corpus(), strategy)
    digest = _corpus_hash(chunks)
    name = f"docs_{strategy}"
    client = _client()
    if not force:
        try:
            existing = client.get_collection(name)
            if (existing.metadata or {}).get("corpus_hash") == digest:
                return existing
        except Exception:  # missing or unreadable collection: rebuild it
            pass
    try:
        client.delete_collection(name)
    except Exception:
        pass
    collection = client.create_collection(name, metadata={"hnsw:space": "cosine", "corpus_hash": digest})
    collection.add(
        ids=[c.chunk_id for c in chunks],
        documents=[c.text for c in chunks],
        embeddings=embed([c.text for c in chunks]).tolist(),
        metadatas=[{"doc_id": c.doc_id, "title": c.title, "section": c.section} for c in chunks],
    )
    return collection


def retrieval_query(text: str, intent: str | None = None, intent_confidence: float = 0.0,
                    min_confidence: float = config.ROUTE_MIN_CONFIDENCE) -> str:
    """The ticket text, with the predicted intent appended when the classifier is confident of it (D-10).

    Short or non-fluent tickets ("same event coming many times") can score every article below the
    relevance floor even when the classifier reads them correctly. Naming the intent in the query
    gives the embedding the topic words the phrasing lacks. It is applied to every ticket the same
    way; fluency is never an input. An unconfident intent is left out so it cannot pull in the
    articles for a misread request.
    """
    if intent and intent_confidence >= min_confidence:
        return f"{text} ({intent.replace('_', ' ')})"
    return text


class Retriever:
    def __init__(self, strategy: str = config.CHUNKING_STRATEGY, min_score: float = config.RETRIEVAL_MIN_SCORE):
        self.strategy = strategy
        self.min_score = min_score
        self.collection = build_index(strategy)

    def rank(self, query: str, k: int = config.RETRIEVAL_TOP_K) -> list[Passage]:
        """Best passage per document, highest score first, with no threshold applied."""
        if not query.strip():
            return []
        found = self.collection.query(
            query_embeddings=embed([query]).tolist(),
            n_results=min(self.collection.count(), k * 8),  # several chunks can come from one document
            include=["documents", "metadatas", "distances"],
        )
        best: dict[str, Passage] = {}
        for chunk_id, text, meta, distance in zip(found["ids"][0], found["documents"][0],
                                                  found["metadatas"][0], found["distances"][0]):
            score = round(1.0 - distance, 4)  # cosine distance back to similarity
            if meta["doc_id"] not in best or score > best[meta["doc_id"]].score:
                best[meta["doc_id"]] = Passage(meta["doc_id"], chunk_id, meta["title"], meta["section"], score, text)
        # ties broken by doc_id so the same query always yields the same order (A5)
        return sorted(best.values(), key=lambda p: (-p.score, p.doc_id))[:k]

    def search(self, query: str, k: int = config.RETRIEVAL_TOP_K) -> list[Passage]:
        """Ranked passages at or above the relevance threshold. May be empty."""
        return [p for p in self.rank(query, k) if p.score >= self.min_score]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or query the documentation index.")
    parser.add_argument("--build", action="store_true", help="rebuild the index from the corpus")
    parser.add_argument("--query", help="text to search for")
    parser.add_argument("--strategy", default=config.CHUNKING_STRATEGY, choices=STRATEGIES)
    args = parser.parse_args()

    if args.build:
        collection = build_index(args.strategy, force=True)
        print(f"indexed {collection.count()} passages ({args.strategy}) at {config.CHROMA_PATH}")
    if args.query:
        retriever = Retriever(args.strategy)
        passages = retriever.search(args.query)
        if not passages:
            print(f"no passage scored at or above {retriever.min_score}")
        for p in passages:
            print(f"{p.score:.3f}  {p.chunk_id:<18} {p.title} [{p.section}]")
            print("       " + p.text.replace("\n", " ")[:160])


if __name__ == "__main__":
    main()
