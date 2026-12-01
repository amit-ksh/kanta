"""Resolve `provider:model` strings to (client, model). Pipeline code never names a vendor."""

from __future__ import annotations

from functools import cache

from app.llm.base import LLMClient

PROVIDERS = ("openai_compat", "anthropic", "sie")


def parse_spec(spec: str) -> tuple[str, str]:
    provider, sep, model = spec.partition(":")
    if not sep or not model or provider not in PROVIDERS:
        raise ValueError(f"Bad LLM spec {spec!r}; expected provider:model, provider in {PROVIDERS}")
    return provider, model


@cache
def _client_for(provider: str) -> LLMClient:
    if provider == "openai_compat":
        from app.llm.openai_compat import OpenAICompatClient

        return OpenAICompatClient()
    if provider == "anthropic":
        from app.llm.anthropic_adapter import AnthropicClient

        return AnthropicClient()
    from app.llm.sie_decide import SIEDecideClient

    return SIEDecideClient()


def resolve(spec: str) -> tuple[LLMClient, str]:
    provider, model = parse_spec(spec)
    return _client_for(provider), model


def complete_json_with_fallback(system, user, schema, spec: str, fallback_spec: str = ""):
    """Try spec, then fallback spec on any failure. Returns (parsed, usage, spec_used)."""
    try:
        client, model = resolve(spec)
        parsed, usage = client.complete_json(system, user, schema, model)
        return parsed, usage, spec
    except Exception:
        if not fallback_spec:
            raise
        client, model = resolve(fallback_spec)
        parsed, usage = client.complete_json(system, user, schema, model)
        return parsed, usage, fallback_spec
