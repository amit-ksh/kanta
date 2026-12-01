"""Bound model retries and collect request timing in the current pipeline step."""

from contextvars import ContextVar
from reprlib import Repr
from time import perf_counter

import httpx

from app.config import settings

model_calls: ContextVar[list[dict] | None] = ContextVar("model_calls", default=None)


class Preview(Repr):
    def repr_bytes(self, value, level):
        return f"<{len(value)} bytes>"


_preview_repr = Preview()
_preview_repr.maxstring = 200
_preview_repr.maxother = 200


def _redact(text: str) -> str:
    for secret in (settings.sie_api_key, settings.openai_compat_api_key, settings.anthropic_api_key):
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


def _preview(value) -> str:
    try:
        return _render_preview(value)
    except Exception:
        return ""


def _render_preview(value) -> str:
    if isinstance(value, dict):
        for key in ("text", "markdown", "document", "images", "classifications", "entities", "scores"):
            if value.get(key):
                value = value[key]
                break
        else:
            if "data" in value:
                return _preview(value["data"])
    choices = value.get("choices") if isinstance(value, dict) else getattr(value, "choices", None)
    if choices:
        choice = choices[0]
        message = choice.get("message") if isinstance(choice, dict) else choice.message
        value = message.get("content") if isinstance(message, dict) else message.content
    if isinstance(value, list) and value and isinstance(value[0], dict) and "role" in value[0]:
        value = next((item["content"] for item in value if item["role"] == "user"), value[0])
    if isinstance(value, str):
        return _redact(value)[:200]
    return _redact(_preview_repr.repr(value))[:200]


def model_error(exc: Exception) -> str:
    return _redact(f"{type(exc).__name__}: {exc}")[:400]


def call_model(engine, model, call, /, *args, trace_input=None, **kwargs):
    records = model_calls.get()
    input_preview = ""
    if records is not None:
        payload = kwargs.get("messages", args[1] if len(args) > 1 else next(iter(args), None))
        input_preview = _preview(trace_input if trace_input is not None else payload)
    for attempt in (1, 2):
        start = perf_counter()
        record = {
            "capability": "chat" if engine.startswith("llm:") else engine.partition(":")[2],
            "engine": engine, "model": model, "attempt": attempt,
            "ok": False, "input_preview": input_preview, "output_preview": "",
        }
        try:
            result = call(*args, **kwargs)
            record["ok"] = True
            if records is not None:
                record["output_preview"] = _preview(result)
            return result
        except Exception as exc:
            record["error"] = model_error(exc)
            status = (exc.response.status_code if isinstance(exc, httpx.HTTPStatusError)
                      else getattr(exc, "status_code", None))
            transient = (
                isinstance(exc, (httpx.TimeoutException, TimeoutError))
                or isinstance(exc.__cause__, httpx.TimeoutException)
                or 500 <= (status or 0) < 600
                or type(exc).__name__ in {"ProvisioningError", "ModelLoadingError", "APITimeoutError"}
            )
            if attempt == 2 or not transient:
                raise
        finally:
            if records is not None:
                record["latency_ms"] = round((perf_counter() - start) * 1000)
                records.append(record)
