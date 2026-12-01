"""Task A6: demo reset (wipe + idempotent re-seed + one case) and restart recovery."""

import importlib.util
import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

import app.config as cfg
from app.channels.base import InboundMessage
from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus
from app.ingest import persist_inbound
from app.main import app
from app.models import Approval, Bill, Message, RunStep, Shipment, Transporter
from tests.test_a4_backend import PHONE, wait_idle
from tests.test_audit_pipeline import audit_db, make_excel  # noqa: F401  (fixture)

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "demo_reset.py"


def load_script():
    spec = importlib.util.spec_from_file_location("demo_reset", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def count(model) -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_reset_wipes_reseeds_idempotently_and_loads_a_case(audit_db, tmp_path, monkeypatch):  # noqa: F811
    real = Path(cfg.REPO_ROOT) / "data" / "synthetic"
    master = json.loads((real / "master.json").read_text(encoding="utf-8-sig"))
    master["billed_history"] = []  # the seed upserts history with a Postgres-only statement
    (tmp_path / "data" / "synthetic").mkdir(parents=True)
    (tmp_path / "data" / "synthetic" / "master.json").write_text(json.dumps(master))
    monkeypatch.setattr(cfg, "REPO_ROOT", tmp_path)
    module = load_script()
    monkeypatch.setattr(module, "CASES_DIR", real / "cases")
    monkeypatch.setattr(settings, "offline_mode", "1")
    plan = [("case-001-clean", "APPROVED"), ("case-013-no-match-lane", None)]

    with SessionLocal() as session:  # leftovers from earlier runs
        session.add(Bill(bill_no="SRR/2611/0457", source_phone="919800001204"))
        session.commit()
    stale = tmp_path / "uploads" / uuid.uuid4().hex
    stale.mkdir(parents=True)
    (stale / "old.pdf").write_bytes(b"x")

    snapshots = []
    for _ in range(2):
        loaded, failures = module.reset(plan, online=False, log=lambda *_: None)
        assert not failures and len(loaded) == 2
        with SessionLocal() as session:
            statuses = sorted(b.status.value for b in session.scalars(select(Bill)))
        snapshots.append((count(Bill), count(Message), count(RunStep), count(Approval),
                          count(Transporter), statuses, count(Shipment)))
    assert snapshots[0] == snapshots[1]
    bills, _, steps, approvals, transporters, statuses, shipments = snapshots[0]
    assert (transporters, shipments) == (len(master["transporters"]), len(master["shipments"]))
    assert (bills, approvals) == (2, 1) and steps > 0
    assert statuses == ["APPROVED", "WAITING_ON_TRANSPORTER"]
    assert not stale.exists()
    with SessionLocal() as session:
        approval = session.scalar(select(Approval))
        assert approval.approver == "Priya (Finance)"
        newest, oldest = (session.scalars(select(Bill).order_by(Bill.created_at.desc())).all())
        assert oldest.created_at < newest.created_at
        assert session.scalar(select(func.count()).select_from(Message).where(
            Message.bill_id == oldest.id, Message.direction == "out")) >= 1


def test_live_cases_are_skipped_and_unknown_ones_rejected():
    module = load_script()
    plan = module.build_plan(["demo-02-detention-hold"])
    assert "demo-02-detention-hold" not in [case for case, _ in plan]
    assert len(plan) == len(module.BACKGROUND) + len(module.DEMO_CASES) - 1
    try:
        module.build_plan(["nope"])
    except SystemExit:
        pass
    else:
        raise AssertionError("unknown --live case accepted")


def test_online_demos_only_enables_live_calls_for_demo_cases(monkeypatch, capsys):
    module = load_script()
    seen = []
    monkeypatch.setattr(settings, "offline_mode", "auto")
    monkeypatch.setattr(module, "db_info", lambda: ("localhost", "test"))
    monkeypatch.setattr(module, "wipe", lambda: [])
    monkeypatch.setattr(module, "clear_uploads", lambda: 0)
    monkeypatch.setattr(module, "run_seed", lambda: seen.append(("seed", not settings.offline)))
    monkeypatch.setattr(module, "move_status", lambda *_: None)
    monkeypatch.setattr(module, "shift_history", lambda *_: None)
    monkeypatch.setattr(module, "print_table", lambda *_: None)

    def load_case(case_id, online):
        assert online == (not settings.offline)
        seen.append((case_id, online))
        return case_id

    monkeypatch.setattr(module, "load_case", load_case)
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    assert module.main(["--online-demos"]) == 2
    assert seen == []

    assert module.main(["--online-demos", "--yes"]) == 0
    assert seen == [
        ("seed", True), *((case, False) for case in module.BACKGROUND),
        *((case, True) for case in module.DEMO_CASES),
    ]
    assert "5 cases use live SIE" in capsys.readouterr().out
    assert settings.offline_mode == "auto"


def test_recover_audits_a_stored_message_that_never_ran(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    workbook = tmp_path / "bill.xlsx"
    make_excel(workbook, charge="Toll", truck="MH 12 AB 1234")
    phone = PHONE.lstrip("+")
    msg = InboundMessage(wa_message_id="sim-recover-1", from_phone=PHONE, type="document",
                         filename="bill.xlsx")
    # The server "crashed" right after storing the message: no run, no audit, status received.
    bill_id = persist_inbound(msg, "simulator", phone, workbook.read_bytes(),
                              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                              None, uuid.uuid4().hex)
    with SessionLocal() as session:
        assert session.get(Bill, bill_id).status == BillStatus.DRAFT
        assert session.get(Bill, bill_id).audit_result is None
        assert count(RunStep) == 0
    with TestClient(app):  # startup runs ingest.recover()
        wait_idle()
    with SessionLocal() as session:
        bill = session.get(Bill, bill_id)
        assert bill.status != BillStatus.DRAFT and bill.audit_result is not None
        assert count(RunStep) > 0
        inbound = session.scalar(select(Message).where(Message.wa_message_id == "sim-recover-1"))
        assert inbound.status == "processed"
