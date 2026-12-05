"""LLM client: Groq's OpenAI-compatible chat API in JSON mode, with a disk cache.

Rules from CLAUDE.md ("rules first, LLM second"):
- every call has a timeout, and failures surface as one exception type, LLMError, so each caller
  can fall back safely (the judge falls back to CONFLICT; extraction reports a clear error);
- output must be a JSON object; callers then validate its shape with Pydantic;
- responses are cached on disk, keyed by model + prompt, so eval runs are reproducible and the
  free-tier quota is not spent twice on the same question.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.config import REPO_ROOT, Settings, get_settings

# Bump to invalidate every cached response (e.g. after changing how requests are built)
CACHE_VERSION = 1


class LLMError(Exception):
    """The LLM could not give a usable answer (timeout, HTTP error, invalid JSON, ...)."""


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str, max_tokens: int = 1024) -> dict[str, Any]: ...


@dataclass
class LLMStats:
    """Counters for the eval report ("LLM calls per ingest", latency)."""

    calls: int = 0  # requests actually sent over the network
    cache_hits: int = 0
    errors: int = 0
    seconds: float = 0.0  # time spent waiting for the network
    prompt_tokens: int = 0  # as reported by the API (cache hits cost nothing)
    completion_tokens: int = 0  # includes the model's hidden reasoning tokens


class GroqClient:
    URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float = 20.0,
        cache_dir: Path | None = None,
        max_retries: int = 1,
        max_wait: float = 5.0,  # longest pause before a retry (the eval runner allows more)
        reasoning_effort: str = "low",
        transport: httpx.BaseTransport | None = None,  # tests inject a fake network here
        sleep=time.sleep,
    ) -> None:
        if not api_key:
            raise LLMError("GROQ_API_KEY is not set")
        self.model = model
        self.timeout = timeout
        self.cache_dir = cache_dir
        self.max_retries = max_retries
        self.max_wait = max_wait
        self.reasoning_effort = reasoning_effort
        self.stats = LLMStats()
        self._sleep = sleep
        self._http = httpx.Client(
            timeout=timeout,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": "memorymesh/0.1"},
        )

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> GroqClient:
        s = settings or get_settings()
        cache_dir = Path(s.llm_cache_dir)
        if not cache_dir.is_absolute():
            cache_dir = REPO_ROOT / cache_dir
        return cls(s.groq_api_key, s.groq_model, s.llm_timeout_seconds, cache_dir)

    # ------------------------------------------------------------------ public API

    def complete_json(self, system: str, user: str, max_tokens: int = 1024) -> dict[str, Any]:
        """Send one chat request in JSON mode; return the parsed JSON object."""
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,  # as deterministic as the API allows
            "max_completion_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if self.model.startswith("openai/gpt-oss"):
            # gpt-oss models "think" before answering; low effort keeps calls fast
            body["reasoning_effort"] = self.reasoning_effort

        key = hashlib.sha256(
            json.dumps({"v": CACHE_VERSION, **body}, sort_keys=True).encode()
        ).hexdigest()
        cached = self._cache_get(key)
        if cached is not None:
            self.stats.cache_hits += 1
            return cached

        content = self._post(body)
        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            self.stats.errors += 1
            raise LLMError("the model did not return valid JSON") from exc
        if not isinstance(data, dict):
            self.stats.errors += 1
            raise LLMError("the model returned JSON, but not an object")

        self._cache_put(key, body, data)
        return data

    # ------------------------------------------------------------------ network

    def _post(self, body: dict[str, Any]) -> str:
        for attempt in range(self.max_retries + 1):
            self.stats.calls += 1
            started = time.perf_counter()
            try:
                response = self._http.post(self.URL, json=body)
            except httpx.TimeoutException as exc:
                self.stats.errors += 1
                raise LLMError(f"no answer within {self.timeout:.0f}s") from exc
            except httpx.HTTPError as exc:
                self.stats.errors += 1
                raise LLMError(f"network error: {type(exc).__name__}") from exc
            finally:
                self.stats.seconds += time.perf_counter() - started

            # Rate limit or server hiccup: wait as long as the server asks and retry. If it asks
            # for longer than max_wait (e.g. a daily quota is used up), fail now: callers have a
            # fallback, and sleeping briefly would only hit the same limit again.
            retryable = response.status_code == 429 or response.status_code >= 500
            wait = _retry_after(response)
            if retryable and attempt < self.max_retries and wait <= self.max_wait:
                self._sleep(wait)
                continue
            if response.status_code != 200:
                self.stats.errors += 1
                raise LLMError(f"HTTP {response.status_code}: {response.text[:200]}")
            try:
                data = response.json()
                content = data["choices"][0]["message"]["content"] or ""
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                self.stats.errors += 1
                raise LLMError("unexpected response format") from exc
            usage = data.get("usage") or {}
            self.stats.prompt_tokens += int(usage.get("prompt_tokens") or 0)
            self.stats.completion_tokens += int(usage.get("completion_tokens") or 0)
            return content
        raise LLMError("unreachable")  # the loop always returns or raises

    # ------------------------------------------------------------------ disk cache

    def _cache_path(self, key: str) -> Path | None:
        return self.cache_dir / f"{key}.json" if self.cache_dir else None

    def _cache_get(self, key: str) -> dict[str, Any] | None:
        path = self._cache_path(key)
        if path is None or not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))["response"]
        except (OSError, ValueError, KeyError):
            return None  # a broken cache file is just a cache miss

    def _cache_put(self, key: str, request: dict[str, Any], response: dict[str, Any]) -> None:
        path = self._cache_path(key)
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # The request is stored too, so cached answers can be audited (no API key in it)
            path.write_text(
                json.dumps({"request": request, "response": response}, indent=1),
                encoding="utf-8",
            )
        except OSError:
            pass  # caching is an optimisation; never fail a call because of it


def _retry_after(response: httpx.Response) -> float:
    try:
        return float(response.headers.get("retry-after", "1"))
    except ValueError:
        return 1.0
