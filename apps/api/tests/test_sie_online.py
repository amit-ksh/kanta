from decimal import Decimal
from typing import Literal

import httpx
import pytest
from pydantic import BaseModel
from sie_sdk.client.errors import RequestError

from app.config import settings
from app.llm.base import Usage
from app.pipeline.steps import extract
from app.schemas.core import ExtractedLR, ExtractedPOD
from app.sie.calls import call_model, model_calls
from app.sie.client import parse_guard_output


def test_flat_schema_and_indian_values():
    schema = extract.flat_schema(ExtractedLR)
    assert set(schema) == {"type", "properties"}
    assert "evidence" not in schema["properties"]
    assert all(prop == {"type": "string"} for prop in schema["properties"].values())
    record = extract.cast_flat(ExtractedLR, {
        "weight_kg": "7,450", "date": "26/11/2026 18:30", "lr_no": "458821",
    })
    assert record.weight_kg == Decimal("7450")
    assert record.date.isoformat() == "2026-11-26T18:30:00+05:30"
    pod = extract.cast_flat(ExtractedPOD, {"unloaded_at": "2026-11-27T12:30:00+05:30", "drops": "2"})
    assert pod.drops == 2
    assert pod.unloaded_at.isoformat() == "2026-11-27T12:30:00+05:30"
    with pytest.raises(ValueError):
        extract.cast_flat(ExtractedPOD, {"unloaded_at": "an unknown day"})
    with pytest.raises(ValueError):
        extract.cast_flat(ExtractedLR, {"weight_kg": "7,45"})
    assert extract.to_amount("1,23,456.00") == Decimal("123456.00")


def test_flat_schema_keeps_enum_and_string_arrays():
    class Sample(BaseModel):
        kind: Literal["lr", "pod"]
        references: list[str]
        numbers: list[int]
        nested: ExtractedLR

    assert extract.flat_schema(Sample)["properties"] == {
        "kind": {"type": "string", "enum": ["lr", "pod"]},
        "references": {"type": "array", "items": {"type": "string"}},
    }


def test_flat_model_errors_fall_through_to_regex(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr(settings, "llm_fallback_model", "openai_compat:fallback")
    monkeypatch.setattr(settings, "sie_extract_llm_model", "primary")

    def broken_extract(*args):
        raise RequestError("unsupported schema", status_code=400)

    class FakeClient:
        def complete_json(self, system, user, schema, model):
            if model == "primary":
                raise TimeoutError("timed out")
            return schema(), Usage()

    monkeypatch.setattr(extract.sie, "extract", broken_extract)
    monkeypatch.setattr("app.llm.registry.resolve", lambda spec: (FakeClient(), spec.split(":")[1]))
    value, attempts = extract.structured("LR No.: 458821", ExtractedLR, extract.parse_lr)
    assert value.lr_no == "458821"
    assert [(a["engine"], a["model"]) for a in attempts] == [
        ("llm:sie:primary", "sie:primary"), ("llm:openai_compat:fallback", "openai_compat:fallback"),
        ("sie:extract", settings.sie_extract_model), ("offline:regex", None),
    ]
    assert "TimeoutError" in attempts[0]["error"]
    assert "empty" in attempts[1]["error"]
    assert "unsupported schema" in attempts[2]["error"]
    assert "error" not in attempts[3]


def test_bill_tables_skip_gliner_and_cast_formatted_amounts(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "0")

    class FakeClient:
        def complete_json(self, system, user, schema, model):
            return schema.model_validate({
                "bill_date": "26/11/2026 18:30",
                "lines": [{"charge_type": "freight", "amount": "18,400.00"}],
            }), Usage()

    monkeypatch.setattr("app.llm.registry.resolve", lambda spec: (FakeClient(), "fake"))
    bill, attempts = extract.structured("Freight | 18,400.00", extract.BillExtract, extract.parse_bill)
    assert bill.lines[0].amount == Decimal("18400.00")
    assert len(attempts) == 1
    assert attempts[0]["model"] == f"sie:{settings.sie_extract_llm_model}"


def test_flat_truck_span_recovers_full_identifier_from_read_text(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "0")
    def unavailable(*args):
        raise TimeoutError("unavailable")

    monkeypatch.setattr(extract, "complete_json_with_fallback", unavailable)
    monkeypatch.setattr(extract.sie, "extract", lambda *args: {
        "lr_no": "458821", "truck_no": "12-AB 1234",
    })
    value, attempts = extract.structured(
        "LR No 458821\nTruck MH 12-AB 1234", ExtractedLR, extract.parse_lr,
    )
    assert value.truck_no == "MH 12-AB 1234"
    assert attempts[-1]["engine"] == "sie:extract"


@pytest.mark.parametrize(("raw", "safe"), [
    ("Safety: Safe\nCategories: None", True),
    ("Safety: Unsafe\nCategories: Violent", False),
    ("Safety: Controversial\nCategories: Unethical Acts", False),
    ("Safety: Safe\nSafety: Unsafe", False),
    ("not unsafe", False),
    ('{"safe": true, "reasons": []}', False),
])
def test_dedicated_guard_output(raw, safe):
    assert parse_guard_output(raw)["safe"] is safe


def test_transport_retries_timeout_once_and_records_both_calls():
    calls = []
    token = model_calls.set(calls)

    def fail():
        raise httpx.ReadTimeout("slow response")

    try:
        with pytest.raises(httpx.ReadTimeout):
            call_model("sie:ocr", "ocr-model", fail)
    finally:
        model_calls.reset(token)

    assert len(calls) == 2
    assert all(c["model"] == "ocr-model" and c["latency_ms"] >= 0 for c in calls)


def test_retry_wrapper_forwards_provider_model_keyword():
    def create(*, model):
        return model

    assert call_model("llm:openai_compat", "example", create, model="example") == "example"
