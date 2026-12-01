"""Model registry and pipeline paths.

Every provider is reached through its OpenAI-compatible endpoint, so adding a model is a
registry entry, not new client code. Prices are USD per million tokens and are only used
for cost reporting; check them against the provider's pricing page before reporting.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PIPELINE_DIR = Path(__file__).resolve().parent
REPO_DIR = PIPELINE_DIR.parent
BENCHMARK_DIR = REPO_DIR / "benchmark"
OUTPUTS_DIR = PIPELINE_DIR / "outputs"

load_dotenv(REPO_DIR / ".env")


@dataclass(frozen=True)
class ModelConfig:
    name: str              # short name used in output paths and method labels
    model_id: str          # provider's model identifier
    base_url: str
    api_key_env: str | None
    open_source: bool
    input_price: float     # USD per 1M input tokens
    output_price: float    # USD per 1M output tokens
    timeout_s: float = 90.0  # per request; a timed-out request is retried

    def api_key(self) -> str:
        if self.api_key_env is None:
            return "not-needed"
        key = os.environ.get(self.api_key_env)
        if not key:
            raise RuntimeError(f"{self.name}: set {self.api_key_env} in .env (see .env.example)")
        return key

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.input_price + completion_tokens * self.output_price) / 1_000_000


MODELS = {
    m.name: m
    for m in (
        ModelConfig(
            name="qwen2.5-coder-7b",
            model_id="qwen2.5-coder:7b",
            base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key_env=None,
            open_source=True,
            input_price=0.0,
            output_price=0.0,
            timeout_s=300.0,  # local inference on long prompts can take minutes
        ),
        ModelConfig(
            name="gpt-oss-120b",
            model_id=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
            base_url="https://api.groq.com/openai/v1",
            api_key_env="GROQ_API_KEY",
            open_source=True,
            input_price=0.15,
            output_price=0.75,
        ),
        ModelConfig(
            name="gemini-flash",
            model_id=os.environ.get("GEMINI_MODEL", "gemini-3.6-flash"),
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            api_key_env="GEMINI_API_KEY",
            open_source=False,
            input_price=0.30,
            output_price=2.50,
        ),
        ModelConfig(
            name="gpt-mini",
            model_id=os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
            base_url="https://api.openai.com/v1",
            api_key_env="OPENAI_API_KEY",
            open_source=False,
            input_price=0.40,
            output_price=1.60,
        ),
    )
}


def get_model(name: str) -> ModelConfig:
    if name not in MODELS:
        raise SystemExit(f"Unknown model {name!r}. Available: {', '.join(MODELS)}")
    return MODELS[name]
