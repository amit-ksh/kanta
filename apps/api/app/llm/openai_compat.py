"""Any OpenAI-compatible endpoint (OpenRouter, Groq, Together, Ollama...)."""

from __future__ import annotations

import json

from openai import BadRequestError, OpenAI

from app.config import settings
from app.llm.base import T, Usage, parse_with_retry
from app.sie.calls import call_model


class OpenAICompatClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 use_json_schema: bool = True):
        self._client = OpenAI(
            base_url=base_url or settings.openai_compat_base_url,
            api_key=api_key or settings.openai_compat_api_key or "missing",
            timeout=settings.model_timeout_s, max_retries=0,
        )
        self.use_json_schema = use_json_schema

    def _raw(self, system, user, schema, model, hint):
        schema_json = schema.model_json_schema()
        sys_prompt = (
            f"{system}\n\nRespond with a single JSON object matching this JSON schema:\n"
            f"{json.dumps(schema_json)}"
        )
        messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user}]
        if hint:
            messages.append({"role": "user", "content": hint})
        if self.use_json_schema:
            fmt = {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema_json},
            }
        else:
            fmt = {"type": "json_object"}
        try:
            resp = call_model(
                "llm:openai_compat", model, self._client.chat.completions.create,
                model=model, messages=messages, response_format=fmt, temperature=0
            )
        except BadRequestError:
            if not self.use_json_schema:
                raise
            # Provider rejected json_schema: degrade to JSON mode (validated by Pydantic anyway).
            resp = call_model(
                "llm:openai_compat", model, self._client.chat.completions.create,
                model=model, messages=messages, response_format={"type": "json_object"},
                temperature=0,
            )
        u = resp.usage
        usage = Usage(
            input_tokens=getattr(u, "prompt_tokens", 0) or 0,
            output_tokens=getattr(u, "completion_tokens", 0) or 0,
        )
        return resp.choices[0].message.content or "", usage

    def complete_json(self, system: str, user: str, schema: type[T], model: str):
        return parse_with_retry(self._raw, system, user, schema, model)
