from app.pipeline.events import EventBus
from app.pipeline.runner import MemoryStore, Runner, Step, StepResult
from app.pipeline.steps import rules
from app.sie.calls import call_model


async def test_resume_skips_ok_steps():
    calls = {"a": 0, "b": 0}
    fail = {"b": True}

    def a(ctx):
        calls["a"] += 1
        return StepResult({"x": 1})

    def b(ctx):
        calls["b"] += 1
        if fail["b"]:
            raise RuntimeError("boom")
        return StepResult({"y": ctx["x"] + 1})

    store = MemoryStore()
    r = Runner([Step("a", a), Step("b", b)], store, EventBus())
    try:
        await r.run("run1", {})
    except RuntimeError:
        pass
    fail["b"] = False
    ctx = await r.run("run1", {})
    assert calls == {"a": 1, "b": 2}
    assert ctx["y"] == 2
    assert [x["status"] for x in store.rows] == ["ok", "failed", "ok"]
    assert all(row["output"]["calls"] == [] for row in store.rows)


async def test_events_replayed():
    bus = EventBus()
    r = Runner([Step("a", lambda c: StepResult({"x": 1}))], MemoryStore(), bus)
    await r.run("r2", {})
    seen = [e async for e in bus.subscribe("r2")]
    assert [e.get("status") for e in seen] == ["running", "ok", "ok"]


def test_rules_step():
    ctx = {
        "lines": [
            {"line_id": "1", "charge_type": "freight", "billed_amount": "20000", "lr_no": "LR1"},
            {"line_id": "2", "charge_type": "detention", "billed_amount": "6000", "lr_no": "LR1"},
        ],
        "shipments": {"LR1": {"gate_in_at": "2026-01-01T08:00:00+00:00",
                              "unloaded_at": "2026-01-02T20:00:00+00:00"}},
        "rate": {"base_rate": "18000", "free_hours": 24, "detention_per_day": "3000",
                 "free_drops": 1, "extra_drop_rate": "1000"},
    }
    out = rules.run(ctx).output["rule_results"]
    assert out[0]["payable_amount"] == "18000.00"
    assert out[1]["payable_amount"] == "3000.00"


async def test_calls_in_persisted_and_streamed_step_outputs():
    bus = EventBus()
    store = MemoryStore()

    def read(ctx):
        value = call_model("sie:ocr", "ocr-model", lambda item: "पाठ " * 200, "image " * 100)
        return StepResult({"text": value}, "sie:ocr", "ocr-model")

    await Runner([Step("classify", read)], store, bus).run("trace", {})
    output = store.rows[0]["output"]
    call, = output["calls"]
    assert call == {
        "capability": "ocr", "engine": "sie:ocr", "model": "ocr-model",
        "latency_ms": call["latency_ms"], "ok": True,
        "input_preview": call["input_preview"], "output_preview": call["output_preview"],
    }
    assert len(call["input_preview"]) <= 200
    assert len(call["output_preview"]) == 200
    assert output["model_calls"][0]["attempt"] == 1
    completed, = [e async for e in bus.subscribe("trace") if "output" in e]
    assert completed["output"]["calls"] == [call]
