"""Single chat interface over OpenAI-compatible endpoints, with a structured call log."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from openai import OpenAI

from config import ModelConfig


@dataclass
class CallRecord:
    stage: str
    messages: list[dict]
    response: dict
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: float
    error: str | None = None


@dataclass
class LLM:
    model: ModelConfig
    temperature: float = 0.0
    max_retries: int = 3
    calls: list[CallRecord] = field(default_factory=list)

    def __post_init__(self):
        self.client = OpenAI(base_url=self.model.base_url, api_key=self.model.api_key(), timeout=300)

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
            start = time.perf_counter()
            try:
                response = self.client.chat.completions.create(**kwargs)
            except Exception as exc:  # noqa: BLE001 - network/provider errors are retried, then logged
                last_error = f"{type(exc).__name__}: {exc}"
                time.sleep(2 ** attempt)
                continue
            latency = (time.perf_counter() - start) * 1000
            message = response.choices[0].message
            out = {"role": "assistant", "content": message.content or ""}
            if message.tool_calls:
                out["tool_calls"] = [
                    {"id": tc.id, "type": "function",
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
                latency_ms=round(latency, 1),
            ))
            return out

        self.calls.append(CallRecord(stage=stage, messages=sent, response={}, prompt_tokens=0,
                                     completion_tokens=0, cost_usd=0.0, latency_ms=0.0,
                                     error=last_error))
        raise RuntimeError(f"{self.model.name} call failed after {self.max_retries} attempts: {last_error}")


def parse_json(text: str) -> dict:
    """Extract a JSON object from model text that may be wrapped in code fences or prose."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        value = json.loads(text[start:end + 1])
        if isinstance(value, dict):
            return value
    raise ValueError(f"No JSON object in model output: {text[:200]!r}")
