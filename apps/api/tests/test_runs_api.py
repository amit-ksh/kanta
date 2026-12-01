import json

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Bill, RunStep
from tests.test_audit_pipeline import audit_db  # noqa: F401

CALL = {"capability": "extract", "engine": "sie:extract", "model": "glm-ocr", "latency_ms": 321,
        "ok": True, "error": None, "input_preview": "in", "output_preview": "out"}


def _seed():
    with SessionLocal() as s:
        bill = Bill(bill_no="SRR/1", run_id="run1")
        s.add(bill)
        s.add_all([
            RunStep(run_id="run1", step="ingest", seq=0, engine="sie", model="m", latency_ms=5,
                    status="failed", error="boom", output={"calls": []}),
            RunStep(run_id="run1", step="ingest", seq=0, engine="sie", model="m", latency_ms=7,
                    status="ok", output={"calls": [CALL]}),
            RunStep(run_id="run1", step="extract", seq=1, engine="code", latency_ms=2,
                    status="ok", output={"calls": []}),
        ])
        s.commit()
        return bill.id


def test_get_run_returns_persisted_steps_and_calls(audit_db):  # noqa: F811
    bill_id = _seed()
    r = TestClient(app).get("/api/runs/run1")
    assert r.status_code == 200
    d = r.json()
    assert (d["run_id"], d["bill_id"], d["bill_no"], d["status"]) == ("run1", bill_id, "SRR/1", "ok")
    assert d["started_at"] and d["finished_at"]
    assert [x["step"] for x in d["steps"]] == ["ingest", "extract"]
    assert d["steps"][0]["status"] == "ok" and d["steps"][0]["output"]["calls"][0]["model"] == "glm-ocr"


def test_get_run_unknown_is_404(audit_db):  # noqa: F811
    assert TestClient(app).get("/api/runs/nope").status_code == 404


def test_sse_replays_persisted_steps(audit_db):  # noqa: F811
    _seed()
    r = TestClient(app).get("/api/runs/run1/events")
    events = [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]
    assert [e.get("step") for e in events] == ["ingest", "extract", None]
    assert events[0]["output"]["calls"][0]["latency_ms"] == 321
    assert events[-1] == {"type": "run", "status": "ok"}
