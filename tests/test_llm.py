"""The provider client retries, falls back, caches and fails fast during an outage (A11)."""

import json

import pytest
import requests

from src import config
from src.llm import LLMClient, ProviderUnavailable, ResponseCache

MESSAGES = [{"role": "user", "content": "hi"}]
OK = (200, {}, json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}))


class Script:
    """A transport that replays a list of responses (or exceptions) and records the models asked for."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.models = []

    def __call__(self, url, headers, payload, timeout):
        self.models.append(payload["model"])
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def client(transport, models=("primary", "backup"), cache=None, clock=lambda: 0.0):
    sleeps = []
    c = LLMClient(models=list(models), api_key="test-key", base_url="https://example.test/v1", cache=cache,
                  transport=transport, sleep=sleeps.append, clock=clock)
    return c, sleeps


def test_success_returns_content_and_model():
    c, _ = client(Script(OK))
    response = c.complete_json(MESSAGES, "PR v1")
    assert (response.content, response.model, response.cached) == ('{"ok": true}', "primary", False)


def test_rate_limit_backs_off_honouring_retry_after_then_succeeds():
    c, sleeps = client(Script((429, {"Retry-After": "3"}, "slow down"), OK))
    assert c.complete_json(MESSAGES, "PR v1").attempts == 2
    assert sleeps == [3.0]


def test_backoff_is_exponential_and_capped(monkeypatch):
    monkeypatch.setattr(config, "LLM_MAX_RETRIES", 3)
    c, sleeps = client(Script((503, {}, ""), (503, {}, ""), (503, {}, ""), OK), models=("primary",))
    c.complete_json(MESSAGES, "PR v1")
    assert sleeps == [1.0, 2.0, 4.0]
    assert LLMClient._backoff(10, {}) == config.LLM_MAX_BACKOFF_S


def test_falls_back_to_the_next_model():
    transport = Script((429, {}, ""), (429, {}, ""), (429, {}, ""), OK)
    c, _ = client(transport)
    assert c.complete_json(MESSAGES, "PR v1").model == "backup"
    assert transport.models == ["primary"] * 3 + ["backup"]


@pytest.mark.parametrize("failure", [requests.Timeout("slow"), requests.ConnectionError("no network")])
def test_timeouts_and_network_errors_are_retried(failure):
    c, _ = client(Script(failure, OK))
    assert c.complete_json(MESSAGES, "PR v1").attempts == 2


def test_bad_key_stops_immediately():
    transport = Script((401, {}, "invalid key"))
    c, _ = client(transport)
    with pytest.raises(ProviderUnavailable, match="401"):
        c.complete_json(MESSAGES, "PR v1")
    assert transport.models == ["primary"]


def test_unreadable_body_moves_to_the_next_model():
    c, _ = client(Script((200, {}, "<html>gateway</html>"), OK))
    assert c.complete_json(MESSAGES, "PR v1").model == "backup"


def test_total_outage_raises_and_opens_the_breaker(monkeypatch):
    monkeypatch.setattr(config, "LLM_BREAKER_THRESHOLD", 2)
    down = requests.ConnectionError("unreachable")
    transport = Script(*[down] * 12)
    c, _ = client(transport, clock=lambda: 100.0)
    for _ in range(2):
        with pytest.raises(ProviderUnavailable):
            c.complete_json(MESSAGES, "PR v1")
    calls_before = len(transport.models)
    with pytest.raises(ProviderUnavailable, match="circuit breaker"):
        c.complete_json(MESSAGES, "PR v1")
    assert len(transport.models) == calls_before  # failed fast, no network call


def test_missing_key_fails_without_a_call():
    transport = Script()
    c = LLMClient(models=["m"], api_key="", base_url="https://example.test/v1", transport=transport)
    with pytest.raises(ProviderUnavailable, match="no API key"):
        c.complete_json(MESSAGES, "PR v1")
    assert transport.models == []


def test_cache_serves_repeats_and_is_keyed_on_prompt_version(tmp_path):
    cache = ResponseCache(tmp_path / "cache.db")
    transport = Script(OK, OK)
    c, _ = client(transport, cache=cache)
    c.complete_json(MESSAGES, "PR v1")
    assert c.complete_json(MESSAGES, "PR v1").cached is True
    assert c.complete_json(MESSAGES, "PR v2").cached is False
    assert len(transport.models) == 2


def test_exhausted_daily_quota_is_not_retried_and_opens_the_breaker():
    quota = (429, {}, json.dumps({"error": {"message": "Rate limit exceeded: free-models-per-day"}}))
    transport = Script(quota, quota)
    c, sleeps = client(transport, clock=lambda: 100.0)
    with pytest.raises(ProviderUnavailable, match="free-models-per-day"):
        c.complete_json(MESSAGES, "PR v1")
    assert transport.models == ["primary", "backup"] and sleeps == []
    with pytest.raises(ProviderUnavailable, match="circuit breaker"):
        c.complete_json(MESSAGES, "PR v1")
