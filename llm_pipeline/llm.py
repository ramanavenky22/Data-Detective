"""Single chat interface over OpenAI-compatible endpoints, with a structured call log."""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from dataclasses import dataclass, field

from openai import (APIConnectionError, APITimeoutError, BadRequestError, InternalServerError, OpenAI,
                    RateLimitError)

from config import ModelConfig

MALFORMED_OUTPUT_ERRORS = ("failed_generation", "Parsing failed", "tool call validation failed")


def _retry_delay(exc: Exception, attempt: int) -> float:
    response = getattr(exc, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    try:
        return min(float(header) + 1, 90.0)
    except (TypeError, ValueError):
        return min(5 * 2 ** attempt, 90.0)


class RateLimiter:
    """Spaces request starts at least 60/rpm seconds apart, per provider endpoint.

    Shared by every LLM object in the process (all models on one endpoint share the
    provider's quota), and counting retries too, so a run never bursts past the limit.
    """

    _lock = threading.Lock()
    _next_slot: dict[str, float] = {}

    @classmethod
    def wait(cls, key: str, rpm: float | None) -> None:
        if not rpm:
            return
        interval = 60.0 / rpm
        with cls._lock:
            now = time.monotonic()
            start = max(now, cls._next_slot.get(key, 0.0))
            cls._next_slot[key] = start + interval
        if start > now:
            time.sleep(start - now)


@dataclass
class CallRecord:
    stage: str
    messages: list[dict]
    response: dict
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: float
    temperature: float = 0.0
    error: str | None = None


@dataclass
class LLM:
    model: ModelConfig
    temperature: float = 0.0
    max_retries: int = 8
    calls: list[CallRecord] = field(default_factory=list)

    def __post_init__(self):
        self.client = OpenAI(base_url=self.model.base_url, api_key=self.model.api_key(),
                             timeout=self.model.timeout_s, max_retries=0)

    def chat(self, stage: str, messages: list[dict], tools: list[dict] | None = None,
             json_mode: bool = False) -> dict:
        """Send one request; return the assistant message as a plain dict.

        Every call (including failed ones) is appended to self.calls with the exact messages
        sent, so raw outputs can be saved and audited per case.
        """
        kwargs = {"model": self.model.model_id, "messages": messages, "temperature": self.temperature}
        if tools:
            kwargs["tools"] = tools
        if json_mode and not tools:
            kwargs["response_format"] = {"type": "json_object"}

        sent = json.loads(json.dumps(messages))
        last_error = None
        for attempt in range(self.max_retries):
            RateLimiter.wait(self.model.base_url, self.model.rpm)
            start = time.perf_counter()
            try:
                response = self.client.chat.completions.create(**kwargs)
            except (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError) as exc:
                # Free tiers rate-limit per minute and providers report overload as 5xx: wait and retry.
                last_error = f"{type(exc).__name__}: {exc}"
                delay = _retry_delay(exc, attempt)
                print(f"    [{self.model.name}/{stage}] {last_error[:120]}; retrying in {delay:.0f}s",
                      file=sys.stderr, flush=True)
                time.sleep(delay)
                continue
            except BadRequestError as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                # Groq rejects malformed model output (unparseable or invented tool calls) with 400.
                # At temperature 0 the same output would repeat, so resample slightly warmer.
                if any(s in str(exc) for s in MALFORMED_OUTPUT_ERRORS) and attempt < 2:
                    kwargs["temperature"] = 0.3
                    print(f"    [{self.model.name}/{stage}] malformed model output; resampling",
                          file=sys.stderr, flush=True)
                    continue
                break
            except Exception as exc:  # noqa: BLE001 - other errors are not retried
                last_error = f"{type(exc).__name__}: {exc}"
                break
            latency = (time.perf_counter() - start) * 1000
            message = response.choices[0].message
            out = {"role": "assistant", "content": message.content or ""}
            if message.tool_calls:
                # Provider-specific fields (e.g. Gemini's thought signatures) must be echoed back
                # unchanged on the next turn, or the provider rejects the conversation.
                out["tool_calls"] = [
                    {**(tc.model_extra or {}), "id": tc.id, "type": "function",
                     "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                    for tc in message.tool_calls
                ]
            usage = response.usage
            prompt_tokens = usage.prompt_tokens if usage else 0
            completion_tokens = usage.completion_tokens if usage else 0
            self.calls.append(CallRecord(
                stage=stage, messages=sent, response=out,
                prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                cost_usd=self.model.cost(prompt_tokens, completion_tokens),
                latency_ms=round(latency, 1), temperature=kwargs["temperature"],
            ))
            return out

        self.calls.append(CallRecord(stage=stage, messages=sent, response={}, prompt_tokens=0,
                                     completion_tokens=0, cost_usd=0.0, latency_ms=0.0,
                                     error=last_error))
        raise RuntimeError(f"{self.model.name} call failed: {last_error}")


def parse_json(text: str) -> dict:
    """Extract a JSON object from model text that may be wrapped in code fences or prose."""
    text = text.strip()
    # Try fenced blocks first (json-tagged ones before others), then the whole text: a reply
    # may put a ```sql block before the ```json block that holds the answer.
    blocks = re.findall(r"```(\w*)\s*(.*?)```", text, re.S)
    candidates = [body for tag, body in blocks if tag.lower() == "json"]
    candidates += [body for tag, body in blocks if tag.lower() != "json"]
    for candidate in candidates + [text]:
        value = _first_object(candidate.strip())
        if value is not None:
            return value
    raise ValueError(f"No JSON object in model output: {text[:200]!r}")


def _first_object(text: str) -> dict | None:
    decoder = json.JSONDecoder()
    index = 0
    while (start := text.find("{", index)) != -1:
        try:
            value, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            index = start + 1
            continue
        if isinstance(value, dict):
            return value  # first complete object; trailing text or extra objects are ignored
        index = start + 1
    return None
