"""Structured JSON over the SIE chat endpoint."""

from __future__ import annotations

import json

from app.llm.base import T, Usage, parse_with_retry
from app.sie.client import get_sdk_client, sdk_call


class SIEDecideClient:
    def _raw(self, system, user, schema, model, hint):
        client = get_sdk_client()
        sys_prompt = f"{system}\n\nReturn only JSON matching: {json.dumps(schema.model_json_schema())}"
        messages = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user}]
        if hint:
            messages.append({"role": "user", "content": hint})
        resp = sdk_call(
            "chat", model, client.chat_completions,
            messages,
            temperature=0,
            include_reasoning=False,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
        )
        u = resp.get("usage", {}) or {}
        usage = Usage(
            input_tokens=u.get("prompt_tokens", 0) or 0,
            output_tokens=u.get("completion_tokens", 0) or 0,
        )
        return resp["choices"][0]["message"].get("content") or "", usage

    def complete_json(self, system: str, user: str, schema: type[T], model: str):
        return parse_with_retry(self._raw, system, user, schema, model)
