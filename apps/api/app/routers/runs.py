import json
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Bill, RunStep
from app.pipeline.events import bus

router = APIRouter(prefix="/api/runs", tags=["runs"])


class RunStepOut(BaseModel):
    """Same shape as the SSE `step` events; `output.calls` holds the per-call trace."""

    type: str = "step"
    step: str
    status: str  # ok | failed
    engine: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    output: dict | None = None
    error: str | None = None


class RunOut(BaseModel):
    run_id: str
    bill_id: str | None = None
    bill_no: str | None = None
    status: str  # running | ok | failed
    started_at: datetime | None = None
    finished_at: datetime | None = None
    steps: list[RunStepOut]


def _load(run_id: str) -> tuple[list[RunStep], Bill | None]:
    with SessionLocal() as s:
        rows = s.scalars(
            select(RunStep).where(RunStep.run_id == run_id).order_by(RunStep.created_at, RunStep.seq)
        ).all()
        bill = s.scalars(select(Bill).where(Bill.run_id == run_id)).first()
        if bill:
            s.expunge(bill)
        for r in rows:
            s.expunge(r)
    return list(rows), bill


def _latest(rows: list[RunStep]) -> list[RunStep]:
    """Latest attempt per step (a resumed run may hold a failed row, then an ok one)."""
    latest: dict[str, RunStep] = {}
    for r in rows:
        latest[r.step] = r
    return sorted(latest.values(), key=lambda r: (r.seq, r.created_at))


def _step(r: RunStep) -> RunStepOut:
    return RunStepOut(step=r.step, status=r.status, engine=r.engine, model=r.model,
                      latency_ms=r.latency_ms, output=r.output, error=r.error)


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: str):
    rows, bill = _load(run_id)
    if not rows and not bill and not bus.active(run_id):
        raise HTTPException(404, "run not found")
    latest = _latest(rows)
    running = bus.active(run_id)
    status = "running" if running else "failed" if any(r.status == "failed" for r in latest) else "ok"
    return RunOut(
        run_id=run_id, bill_id=bill.id if bill else None, bill_no=bill.bill_no if bill else None,
        status=status, started_at=rows[0].created_at if rows else None,
        finished_at=None if running or not rows else rows[-1].created_at,
        steps=[_step(r) for r in latest],
    )


@router.get("/{run_id}/events")
async def run_events(run_id: str):
    def sse(e: dict) -> str:
        return f"data: {json.dumps(e, default=str)}\n\n"

    async def gen():
        if bus.active(run_id):
            # still running in this process: the bus replays its history, then goes live
            async for e in bus.subscribe(run_id):
                yield sse(e)
            return
        # finished or restarted: replay what was persisted
        latest = _latest(_load(run_id)[0])
        for r in latest:
            yield sse(_step(r).model_dump(mode="json"))
        if latest:
            yield sse({"type": "run",
                       "status": "failed" if any(r.status == "failed" for r in latest) else "ok"})

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})
