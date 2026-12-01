"""Small step runner: ordered steps, each persisted to run_step, resumable, emits events."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.pipeline.events import EventBus, bus
from app.sie.calls import model_calls, model_error


@dataclass
class StepResult:
    output: dict[str, Any] = field(default_factory=dict)
    engine: str = "code"  # sie | llm | code
    model: str | None = None


class StepFailure(RuntimeError):
    def __init__(self, message: str, output: dict):
        super().__init__(message)
        self.output = output


@dataclass
class Step:
    name: str
    fn: Callable[[dict[str, Any]], StepResult]  # sync; run in a thread. ctx is a plain dict.


@dataclass
class StepRecord:
    step: str
    status: str  # ok | failed
    output: dict | None = None


class StepStore(Protocol):
    def load(self, run_id: str) -> list[StepRecord]: ...
    def save(
        self, run_id: str, seq: int, step: str, *, engine: str | None, model: str | None,
        input: dict | None, output: dict | None, latency_ms: int, status: str,
        error: str | None,
    ) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def load(self, run_id):
        latest: dict[str, dict] = {}
        for r in self.rows:
            if r["run_id"] == run_id:
                latest[r["step"]] = r
        return [StepRecord(r["step"], r["status"], r["output"]) for r in latest.values()]

    def save(self, run_id, seq, step, **kw):
        self.rows.append({"run_id": run_id, "seq": seq, "step": step, **kw})


class DbStore:
    def load(self, run_id):
        from sqlalchemy import select

        from app.db import SessionLocal
        from app.models import RunStep

        with SessionLocal() as s:
            rows = s.scalars(
                select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.created_at)
            ).all()
        latest = {r.step: r for r in rows}
        return [StepRecord(r.step, r.status, r.output) for r in latest.values()]

    def save(self, run_id, seq, step, *, engine, model, input, output, latency_ms, status, error):
        from app.db import SessionLocal
        from app.models import RunStep

        with SessionLocal() as s:
            s.add(RunStep(run_id=run_id, step=step, seq=seq, engine=engine, model=model,
                          input=input, output=output, latency_ms=latency_ms, status=status,
                          error=error))
            s.commit()


def _jsonable(d: Any) -> Any:
    import json

    return json.loads(json.dumps(d, default=str))


def _trace_calls(calls: list[dict]) -> dict:
    return {
        "calls": [{k: v for k, v in call.items() if k != "attempt"} for call in calls],
        **({"model_calls": [
            {k: v for k, v in call.items() if k in {"engine", "model", "attempt", "latency_ms", "error"}}
            for call in calls
        ]} if calls else {}),
    }


class Runner:
    def __init__(self, steps: list[Step], store: StepStore, events: EventBus = bus) -> None:
        self.steps = steps
        self.store = store
        self.events = events

    async def run(self, run_id: str, ctx: dict[str, Any]) -> dict[str, Any]:
        """Run all steps in order. Steps already `ok` for this run_id are skipped (resume)."""
        done = {r.step: r for r in self.store.load(run_id) if r.status == "ok"}
        ok = True
        try:
            for seq, step in enumerate(self.steps):
                if step.name in done:
                    ctx.update(done[step.name].output or {})
                    self.events.publish(run_id, {"type": "step", "step": step.name,
                                                 "status": "skipped"})
                    continue
                self.events.publish(run_id, {"type": "step", "step": step.name,
                                             "status": "running"})
                inp = _jsonable(ctx)
                t0 = time.perf_counter()
                calls = []
                token = model_calls.set(calls)
                try:
                    res = await asyncio.to_thread(step.fn, ctx)
                except Exception as e:  # noqa: BLE001
                    ms = int((time.perf_counter() - t0) * 1000)
                    err = model_error(e)
                    out = dict(e.output) if isinstance(e, StepFailure) else {}
                    out.update(_trace_calls(calls))
                    self.store.save(run_id, seq, step.name, engine=None, model=None, input=inp,
                                    output=out or None, latency_ms=ms, status="failed", error=err)
                    self.events.publish(run_id, {"type": "step", "step": step.name,
                                                 "status": "failed", "error": err, "output": out})
                    ok = False
                    raise
                finally:
                    model_calls.reset(token)
                ms = int((time.perf_counter() - t0) * 1000)
                out = _jsonable(res.output)
                ctx.update(res.output)
                out.update(_trace_calls(calls))
                self.store.save(run_id, seq, step.name, engine=res.engine, model=res.model,
                                input=inp, output=out, latency_ms=ms, status="ok", error=None)
                self.events.publish(run_id, {"type": "step", "step": step.name, "status": "ok",
                                             "engine": res.engine, "model": res.model,
                                             "latency_ms": ms, "output": out})
        finally:
            self.events.publish(run_id, {"type": "run", "status": "ok" if ok else "failed"})
            self.events.finish(run_id)
        return ctx
