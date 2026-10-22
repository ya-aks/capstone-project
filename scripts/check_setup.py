"""Day-one environment check (Setup Guide sections 01-05).

Run from the project root with the virtual environment active:
    python scripts/check_setup.py            # full check, including one model call
    python scripts/check_setup.py --skip-llm # everything except the model call
"""

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "your_key_here"
results = []


def check(name):
    def wrap(fn):
        def run(*args):
            try:
                detail = fn(*args)
                results.append((name, "ok", detail or ""))
            except Exception as exc:  # report every failure rather than stopping at the first
                results.append((name, "FAIL", f"{type(exc).__name__}: {exc}"))
        return run
    return wrap


@check("python >= 3.10")
def check_python():
    assert sys.version_info >= (3, 10), sys.version
    in_venv = sys.prefix != sys.base_prefix
    assert in_venv, "not running inside a virtual environment; run `source .venv/bin/activate`"
    return f"{sys.version.split()[0]} at {sys.executable}"


@check("core imports")
def check_imports():
    import chromadb, fastapi, langchain, langgraph, prometheus_client, sentence_transformers  # noqa: F401,E401
    return f"langchain {langchain.__version__}, chromadb {chromadb.__version__}"


@check(".env loaded")
def check_env():
    from dotenv import load_dotenv
    assert load_dotenv(ROOT / ".env"), ".env not found in project root; run `cp .env.example .env`"
    for var in ("MODEL_NAME", "EMBEDDING_MODEL", "CHROMA_PATH", "DATABASE_URL", "DATA_DIR"):
        assert os.getenv(var), f"{var} is missing from .env"
    return f"model={os.environ['MODEL_NAME']}"


@check("datasets readable")
def check_datasets():
    data_dir = ROOT / os.environ["DATA_DIR"]
    counts = {}
    for name in ("development_tickets", "validation_tickets", "ground_truth_responses", "documentation"):
        with open(data_dir / f"{name}.json", encoding="utf-8") as f:
            counts[name] = len(json.load(f))
    return ", ".join(f"{k}={v}" for k, v in counts.items())


@check("embedding model")
def check_embeddings():
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(os.environ["EMBEDDING_MODEL"])  # downloads once (~90 MB), cached afterwards
    vector = model.encode("Reply with the word ready.")
    return f"{os.environ['EMBEDDING_MODEL']} -> {len(vector)} dimensions"


@check("chroma persistence")
def check_chroma():
    import chromadb
    client = chromadb.PersistentClient(path=str(ROOT / os.environ["CHROMA_PATH"]))
    collection = client.get_or_create_collection("setup_check")
    collection.upsert(ids=["probe"], documents=["setup probe"], embeddings=[[0.1, 0.2, 0.3]])
    found = collection.get(ids=["probe"])["ids"]
    client.delete_collection("setup_check")
    assert found == ["probe"], found
    return os.environ["CHROMA_PATH"]


@check("sqlite decision log")
def check_sqlite():
    path = ROOT / os.environ["DATABASE_URL"].removeprefix("sqlite:///")
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute("SELECT 1")
    return str(path.relative_to(ROOT))


@check("model provider call")
def check_llm():
    import requests
    key = os.getenv("OPENROUTER_API_KEY", "").strip()
    assert key and key != PLACEHOLDER, "OPENROUTER_API_KEY is still the placeholder; put your key in .env"
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": os.environ["MODEL_NAME"],
              "messages": [{"role": "user", "content": "Reply with the word ready."}]},
        timeout=30,
    )
    assert response.ok, f"HTTP {response.status_code}: {response.text[:200]}"
    return response.json()["choices"][0]["message"]["content"].strip()[:60]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-llm", action="store_true", help="skip the live model provider call")
    args = parser.parse_args()

    check_python()
    check_imports()
    check_env()
    check_datasets()
    check_embeddings()
    check_chroma()
    check_sqlite()
    if not args.skip_llm:
        check_llm()

    for name, status, detail in results:
        print(f"[{status:>4}] {name:<22} {detail}")
    sys.exit(0 if all(status == "ok" for _, status, _ in results) else 1)


if __name__ == "__main__":
    main()
