"""Provider-agnostic LLM interface. Pipeline code only depends on this."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float | None = None
    retries: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.latency_ms += other.latency_ms
        self.retries += other.retries
        if other.cost_usd is not None:
            self.cost_usd = (self.cost_usd or 0.0) + other.cost_usd


class LLMClient(Protocol):
    def complete_json(
        self, system: str, user: str, schema: type[T], model: str
    ) -> tuple[T, Usage]: ...


class LLMError(RuntimeError):
    pass


def parse_with_retry(
    raw_call,  # (system, user, schema, model, error_hint|None) -> (raw_json_text, Usage)
    system: str,
    user: str,
    schema: type[T],
    model: str,
) -> tuple[T, Usage]:
    """Call the provider, validate against the schema, retry once with the validation error."""
    total = Usage()
    hint: str | None = None
    last_err: Exception | None = None
    for _attempt in range(2):
        t0 = time.perf_counter()
        text, usage = raw_call(system, user, schema, model, hint)
        usage.latency_ms = usage.latency_ms or int((time.perf_counter() - t0) * 1000)
        total.add(usage)
        try:
            return schema.model_validate_json(_strip_fences(text)), total
        except (ValidationError, json.JSONDecodeError, ValueError) as e:
            last_err = e
            total.retries += 1
            hint = f"Your previous output was invalid: {e}. Return only valid JSON for the schema."
    raise LLMError(f"Output failed validation after retry: {last_err}")


def _strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return t.strip()
