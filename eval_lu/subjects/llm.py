"""Minimal OpenAI-compatible LLM client with retries and on-disk caching.

Used by both the agent under test (subjects) and the binary judge.
Cache: one JSONL file keyed by sha256(model + temperature + messages + tools),
so re-running experiments does not re-pay for identical calls.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE = ROOT / "runs" / "_cache" / "llm.jsonl"


def load_dotenv(path: Path | None = None) -> None:
    """Minimal .env loader (KEY=VALUE lines); does not override existing env vars."""
    env = path or ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_dotenv()


class LLMError(Exception):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class ChatResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str = ""
    latency_ms: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


def _cache_key(model: str, temperature: float, messages: list[dict], tools: list[dict] | None) -> str:
    payload = json.dumps(
        {"model": model, "temperature": temperature, "messages": messages, "tools": tools},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _load_cache(path: Path) -> dict[str, dict]:
    cache: dict[str, dict] = {}
    if path.exists():
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    cache[rec["key"]] = rec["response"]
    return cache


def _append_cache(path: Path, key: str, response: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"key": key, "response": response}, ensure_ascii=False) + "\n")


class LLMClient:
    """Thin wrapper over the official openai SDK."""

    def __init__(
        self,
        default_model: str | None = None,
        cache_path: str | Path = DEFAULT_CACHE,
        max_retries: int = 2,
        timeout: float = 60.0,
    ):
        self.default_model = default_model or os.environ.get("STRONG_MODEL", "deepseek-chat")
        self.cache_path = Path(cache_path)
        self.max_retries = max_retries
        self.timeout = timeout

    def _client(self):
        from openai import OpenAI

        api_key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("OPENAI_API_KEY")
        base_url = os.environ.get("DEEPSEEK_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
        if not api_key:
            raise LLMError("no API key: set DEEPSEEK_API_KEY in .env")
        return OpenAI(api_key=api_key, base_url=base_url, timeout=self.timeout)

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> ChatResponse:
        model = model or self.default_model
        key = _cache_key(model, temperature, messages, tools)
        cache = _load_cache(self.cache_path)
        if key in cache:
            return self._decode(cache[key], model, 0.0, cached=True)

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                client = self._client()
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                }
                if tools:
                    kwargs["tools"] = tools
                    kwargs["tool_choice"] = "auto"
                started = time.perf_counter()
                resp = client.chat.completions.create(**kwargs)
                latency = (time.perf_counter() - started) * 1000.0
                msg = resp.choices[0].message
                raw = {
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                        for tc in (msg.tool_calls or [])
                    ],
                    "model": resp.model or model,
                    "prompt_tokens": getattr(resp.usage, "prompt_tokens", None),
                    "completion_tokens": getattr(resp.usage, "completion_tokens", None),
                }
                _append_cache(self.cache_path, key, raw)
                return self._decode(raw, model, latency, cached=False)
            except LLMError:
                raise
            except Exception as exc:  # network / auth / rate limit
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
        raise LLMError(f"chat failed after retries: {last_err}")

    @staticmethod
    def _decode(raw: dict, model: str, latency_ms: float, cached: bool) -> ChatResponse:
        calls: list[ToolCall] = []
        for tc in raw.get("tool_calls", []):
            args_raw = tc.get("arguments", "{}")
            err = None
            try:
                args = json.loads(args_raw) if isinstance(args_raw, str) else dict(args_raw)
                if not isinstance(args, dict):
                    args, err = {}, "arguments must be a JSON object"
            except Exception:
                args, err = {}, f"invalid JSON arguments: {args_raw[:80]}"
            calls.append(ToolCall(id=tc.get("id", ""), name=tc.get("name", ""), arguments=args, error=err))
        return ChatResponse(
            content=raw.get("content", ""),
            tool_calls=calls,
            model=raw.get("model", model),
            latency_ms=latency_ms,
            prompt_tokens=raw.get("prompt_tokens"),
            completion_tokens=raw.get("completion_tokens"),
        )
