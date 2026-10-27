"""Calls to the model provider, built to survive a free tier (A11).

- Any OpenAI-compatible endpoint: OpenRouter by default, or Groq via LLM_BASE_URL and LLM_API_KEY.
- Responses are cached on disk, keyed on the prompt version, model and messages. Reruns are
  reproducible and do not spend the daily allowance.
- 429, 5xx and timeouts are retried with exponential backoff (honouring Retry-After), then the
  next model in MODEL_FALLBACKS is tried.
- A circuit breaker opens after repeated total failures. While it is open every call fails
  immediately, so a provider outage turns into fast escalations rather than a run that waits
  out every retry on every ticket.
"""

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

import requests

from src import config

RETRYABLE = {408, 409, 425, 429, 500, 502, 503, 504}
# A used-up daily allowance cannot recover by retrying, unlike a per-minute rate limit.
QUOTA_EXHAUSTED = ("per-day", "per day", "quota", "insufficient credits")


class ProviderUnavailable(Exception):
    """The provider could not produce a response; the caller should escalate."""


@dataclass
class LLMResponse:
    content: str
    model: str
    cached: bool
    attempts: int
    latency_ms: float


def requests_transport(url: str, headers: dict, payload: dict, timeout: float) -> tuple[int, dict, str]:
    response = requests.post(url, headers=headers, json=payload, timeout=timeout)
    return response.status_code, dict(response.headers), response.text


class ResponseCache:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.connection.execute("CREATE TABLE IF NOT EXISTS responses "
                                "(key TEXT PRIMARY KEY, model TEXT, content TEXT, created_at REAL)")

    def get(self, key: str) -> tuple[str, str] | None:
        return self.connection.execute("SELECT model, content FROM responses WHERE key = ?", (key,)).fetchone()

    def put(self, key: str, model: str, content: str) -> None:
        with self.lock, self.connection:
            self.connection.execute("INSERT OR REPLACE INTO responses VALUES (?, ?, ?, ?)",
                                    (key, model, content, time.time()))


class LLMClient:
    def __init__(self, models: list[str] | None = None, api_key: str | None = None, base_url: str | None = None,
                 cache: ResponseCache | None = None, transport: Callable = requests_transport,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.models = models or config.LLM_MODELS
        self.api_key = api_key if api_key is not None else config.LLM_API_KEY
        self.url = (base_url or config.LLM_BASE_URL).rstrip("/") + "/chat/completions"
        self.cache = cache
        self.transport, self.sleep, self.clock = transport, sleep, clock
        self.consecutive_failures = 0
        self.open_until = 0.0

    @staticmethod
    def cache_key(prompt_version: str, models: list[str], messages: list[dict]) -> str:
        payload = json.dumps({"v": prompt_version, "models": models, "messages": messages}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    def complete_json(self, messages: list[dict], prompt_version: str) -> LLMResponse:
        started = time.perf_counter()
        key = self.cache_key(prompt_version, self.models, messages)
        if self.cache and (hit := self.cache.get(key)):
            return LLMResponse(hit[1], hit[0], True, 0, round((time.perf_counter() - started) * 1000, 1))
        if not self.api_key or self.api_key == "your_key_here":
            raise ProviderUnavailable("no API key configured")
        if self.clock() < self.open_until:
            raise ProviderUnavailable("circuit breaker open after repeated provider failures")

        attempts, errors, quota_hits = 0, [], 0
        for model in self.models:
            for attempt in range(config.LLM_MAX_RETRIES + 1):
                attempts += 1
                status, headers, text = self._post(model, messages)
                if status == 200:
                    content = self._content(text)
                    if content is not None:
                        self.consecutive_failures = 0
                        if self.cache:
                            self.cache.put(key, model, content)
                        latency = round((time.perf_counter() - started) * 1000, 1)
                        return LLMResponse(content, model, False, attempts, latency)
                    errors.append(f"{model}: empty or unreadable response")
                    break
                errors.append(f"{model}: HTTP {status} {self._error_message(text)}")
                if status == 401:  # a bad key fails every model, so stop here
                    self._fail()
                    raise ProviderUnavailable("provider rejected the API key (HTTP 401)")
                if status == 429 and any(marker in text.lower() for marker in QUOTA_EXHAUSTED):
                    quota_hits += 1
                    break
                if status not in RETRYABLE or attempt == config.LLM_MAX_RETRIES:
                    break
                self.sleep(self._backoff(attempt, headers))
        self._fail(open_now=quota_hits == len(self.models))
        raise ProviderUnavailable("; ".join(dict.fromkeys(errors)))

    def _post(self, model: str, messages: list[dict]) -> tuple[int, dict, str]:
        payload = {"model": model, "messages": messages, "temperature": 0, "seed": 7,
                   "response_format": {"type": "json_object"}}
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        try:
            return self.transport(self.url, headers, payload, config.LLM_TIMEOUT_S)
        except requests.Timeout:
            return 504, {}, "timeout"
        except requests.RequestException as exc:  # DNS failure, refused connection, no network
            return 503, {}, f"{type(exc).__name__}: {exc}"

    @staticmethod
    def _content(text: str) -> str | None:
        try:
            content = json.loads(text)["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            return None
        return content if isinstance(content, str) and content.strip() else None

    @staticmethod
    def _backoff(attempt: int, headers: dict) -> float:
        retry_after = {k.lower(): v for k, v in headers.items()}.get("retry-after")
        try:
            wait = float(retry_after) if retry_after else 2.0 ** attempt
        except ValueError:
            wait = 2.0 ** attempt
        return min(wait, config.LLM_MAX_BACKOFF_S)

    @staticmethod
    def _error_message(text: str) -> str:
        try:
            message = json.loads(text)["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = text
        return " ".join(str(message).split())[:100]

    def _fail(self, open_now: bool = False) -> None:
        self.consecutive_failures += 1
        if open_now or self.consecutive_failures >= config.LLM_BREAKER_THRESHOLD:
            self.open_until = self.clock() + config.LLM_BREAKER_COOLDOWN_S


class OfflineClient:
    """Never calls the provider or the cache: every answer escalates. For outage drills (--no-llm)."""

    def complete_json(self, messages: list[dict], prompt_version: str) -> LLMResponse:
        raise ProviderUnavailable("offline mode: the model provider is disabled for this run")


@lru_cache(maxsize=1)
def default_client() -> LLMClient:
    return LLMClient(cache=ResponseCache(config.LLM_CACHE_PATH))
