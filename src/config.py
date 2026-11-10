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

# What happens to an answer that passes routing, generation and every guardrail (D-11):
#   send    it goes to the customer at once (the evaluated behaviour, so the default)
#   review  it waits as a draft_for_review until a support agent approves it
# REVIEW_TIERS puts named customer tiers into review whatever the mode, e.g. "enterprise".
DELIVERY_MODES = ("send", "review")
AUTO_RESPOND_MODE = os.getenv("AUTO_RESPOND_MODE", "send").strip().lower()
if AUTO_RESPOND_MODE not in DELIVERY_MODES:
    raise ValueError(f"AUTO_RESPOND_MODE must be one of {', '.join(DELIVERY_MODES)}, not {AUTO_RESPOND_MODE!r}")
REVIEW_TIERS = frozenset(t.strip().lower() for t in os.getenv("REVIEW_TIERS", "").split(",") if t.strip())

# Model provider. Any OpenAI-compatible endpoint works: OpenRouter by default, or for Groq set
# LLM_BASE_URL=https://api.groq.com/openai/v1 and LLM_API_KEY to a Groq key.
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("OPENROUTER_API_KEY", "")
MODEL_NAME = os.getenv("MODEL_NAME", "nvidia/nemotron-3.5-super-vl:free")
LLM_MODELS = [MODEL_NAME] + [m.strip() for m in os.getenv("MODEL_FALLBACKS", "").split(",") if m.strip()]
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "20"))
LLM_MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "2"))
LLM_MAX_BACKOFF_S = float(os.getenv("LLM_MAX_BACKOFF_S", "8"))
LLM_BREAKER_THRESHOLD = int(os.getenv("LLM_BREAKER_THRESHOLD", "3"))
LLM_BREAKER_COOLDOWN_S = float(os.getenv("LLM_BREAKER_COOLDOWN_S", "120"))
LLM_CACHE_PATH = _path("LLM_CACHE_PATH", "storage/llm_cache.db")
PROMPTS_DIR = ROOT / "prompts"

# Grounding guardrail: minimum similarity between an answer sentence and its cited passage (D-06).
GROUNDING_MIN_SIMILARITY = float(os.getenv("GROUNDING_MIN_SIMILARITY", "0.60"))

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./storage/decisions.db")
DECISION_DB_PATH = _path("DECISION_DB_PATH", DATABASE_URL.removeprefix("sqlite:///"))
