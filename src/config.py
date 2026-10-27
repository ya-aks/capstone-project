"""Settings read from .env, with paths resolved against the project root.

Resolving paths here, once, means the index is written and read from the same place whichever
directory a command is launched from (Setup Guide, "Chroma returns no results").
"""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _path(name: str, default: str) -> Path:
    path = Path(os.getenv(name, default))
    return path if path.is_absolute() else ROOT / path


DATA_DIR = _path("DATA_DIR", "Capstone_Pack/05_Datasets")
DOCS_PATH = _path("DOCS_PATH", str(DATA_DIR / "documentation.json"))
CHROMA_PATH = _path("CHROMA_PATH", "storage/chroma")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "5"))
# Both values were chosen from development data; see docs/decisions.md (D-01, D-02).
CHUNKING_STRATEGY = os.getenv("CHUNKING_STRATEGY", "document")
# Cosine similarity below which a passage is treated as irrelevant and dropped.
RETRIEVAL_MIN_SCORE = float(os.getenv("RETRIEVAL_MIN_SCORE", "0.30"))

# Routing thresholds, chosen from development data; see docs/decisions.md (D-03).
ROUTE_MIN_CONFIDENCE = float(os.getenv("ROUTE_MIN_CONFIDENCE", "0.95"))
ROUTE_INCIDENT_URGENCY = float(os.getenv("ROUTE_INCIDENT_URGENCY", "0.30"))
# Creating this file stops all automatic answers on the next ticket, with no restart or deploy.
KILL_SWITCH_PATH = _path("KILL_SWITCH_PATH", "storage/AUTO_RESPOND_DISABLED")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./storage/decisions.db")
DECISION_DB_PATH = _path("DECISION_DB_PATH", DATABASE_URL.removeprefix("sqlite:///"))
