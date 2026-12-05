"""The LLM client, tested against a fake network (httpx.MockTransport): no real API calls."""

import json

import httpx
import pytest

from app.llm import GroqClient, LLMError


def _reply(content: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})


def _client(handler, tmp_path=None, **kw) -> GroqClient:
    return GroqClient(
        "test-key",
        "openai/gpt-oss-120b",
        cache_dir=tmp_path,
        transport=httpx.MockTransport(handler),
        sleep=lambda _: None,
        **kw,
    )


def test_returns_parsed_json_and_sends_json_mode():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        seen["auth"] = request.headers["authorization"]
        return _reply('{"facts": []}')

    assert _client(handler).complete_json("sys", "user") == {"facts": []}
    assert seen["response_format"] == {"type": "json_object"}
    assert seen["temperature"] == 0
    assert seen["auth"] == "Bearer test-key"


def test_disk_cache_avoids_a_second_call(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return _reply('{"ok": true}')

    client = _client(handler, tmp_path)
    assert client.complete_json("s", "u") == {"ok": True}
    assert client.complete_json("s", "u") == {"ok": True}
    assert len(calls) == 1 and client.stats.cache_hits == 1

    # a fresh client (new process) reuses the cache file too
    assert _client(handler, tmp_path).complete_json("s", "u") == {"ok": True}
    assert len(calls) == 1
    assert "test-key" not in next(tmp_path.iterdir()).read_text()  # never cache the key

    client.complete_json("s", "a different question")
    assert len(calls) == 2


@pytest.mark.parametrize("content", ["not json", "[1, 2]"])
def test_invalid_output_raises_llm_error(content):
    with pytest.raises(LLMError):
        _client(lambda r: _reply(content)).complete_json("s", "u")


def test_http_error_raises_llm_error():
    with pytest.raises(LLMError, match="HTTP 401"):
        _client(lambda r: httpx.Response(401, text="bad key")).complete_json("s", "u")


def test_rate_limit_is_retried_once():
    responses = [httpx.Response(429, headers={"retry-after": "2"}), _reply('{"ok": 1}')]
    client = _client(lambda r: responses.pop(0))
    assert client.complete_json("s", "u") == {"ok": 1}
    assert client.stats.calls == 2


def test_long_rate_limit_wait_fails_fast_instead_of_sleeping():
    slept = []
    client = GroqClient(
        "test-key",
        "openai/gpt-oss-120b",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(429, headers={"retry-after": "600"})
        ),
        sleep=slept.append,
        max_retries=3,
        max_wait=60,
    )
    with pytest.raises(LLMError, match="HTTP 429"):
        client.complete_json("s", "u")
    assert slept == [] and client.stats.calls == 1


def test_token_usage_is_counted():
    reply = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": '{"ok": 1}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 30},
        },
    )
    client = _client(lambda r: reply)
    client.complete_json("s", "u")
    assert (client.stats.prompt_tokens, client.stats.completion_tokens) == (120, 30)


def test_timeout_raises_llm_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    client = _client(handler)
    with pytest.raises(LLMError, match="no answer"):
        client.complete_json("s", "u")
    assert client.stats.errors == 1


def test_missing_key_is_reported_clearly():
    with pytest.raises(LLMError, match="GROQ_API_KEY"):
        GroqClient("", "m")
