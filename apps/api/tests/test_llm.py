import pytest
from pydantic import BaseModel

from app.llm.base import LLMError, Usage, parse_with_retry
from app.llm.registry import parse_spec


class Out(BaseModel):
    x: int


def test_parse_spec():
    assert parse_spec("openai_compat:qwen/qwen3-32b") == ("openai_compat", "qwen/qwen3-32b")
    assert parse_spec("sie:decide") == ("sie", "decide")
    with pytest.raises(ValueError):
        parse_spec("nonsense")
    with pytest.raises(ValueError):
        parse_spec("foo:bar")


def test_retry_then_ok():
    calls = []

    def raw(system, user, schema, model, hint):
        calls.append(hint)
        return ('{"x": "bad"}' if len(calls) == 1 else '```json\n{"x": 3}\n```'), Usage(1, 1, 5)

    parsed, usage = parse_with_retry(raw, "s", "u", Out, "m")
    assert parsed.x == 3 and usage.retries == 1 and usage.input_tokens == 2
    assert calls[0] is None and calls[1]


def test_retry_exhausted():
    with pytest.raises(LLMError):
        parse_with_retry(lambda *a: ("nope", Usage()), "s", "u", Out, "m")
