"""Native Anthropic SDK; structured output via forced tool use with the schema."""

from __future__ import annotations

import json

import anthropic

from app.config import settings
from app.llm.base import T, Usage, parse_with_retry
from app.sie.calls import call_model


class AnthropicClient:
    def __init__(self, api_key: str | None = None):
        self._client = anthropic.Anthropic(
            api_key=api_key or settings.anthropic_api_key or None,
            timeout=settings.model_timeout_s, max_retries=0,
        )

    def _raw(self, system, user, schema, model, hint):
        tool = {
            "name": "emit",
            "description": f"Return the {schema.__name__} result.",
            "input_schema": schema.model_json_schema(),
        }
        content = user if not hint else f"{user}\n\n{hint}"
        resp = call_model(
            "llm:anthropic", model, self._client.messages.create,
            model=model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": content}],
            tools=[tool],
            tool_choice={"type": "tool", "name": "emit"},
        )
        text = "{}"
        for block in resp.content:
            if block.type == "tool_use":
                text = json.dumps(block.input)
                break
        usage = Usage(
            input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens
        )
        return text, usage

    def complete_json(self, system: str, user: str, schema: type[T], model: str):
        return parse_with_retry(self._raw, system, user, schema, model)
