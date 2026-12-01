
import json
import sys
from decimal import Decimal
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, func, select

from app import ingest
from app.cli import main
from app.config import Settings, settings
from app.db import SessionLocal
from app.enums import BillStatus, MatchBand, Verdict
from app.llm.base import Usage
from app.main import app
from app.models import Approval, Base, LineOverride, RateContract, RateLine, Shipment, Transporter
from app.pipeline.entry import audit_documents
from app.pipeline.steps import act, decide
from app.pipeline.steps.classify import kind_for, language
from app.pipeline.steps.extract import parse_bill, parse_excel, parse_lr, parse_pod
from app.pipeline.steps.match import normalize_truck
from app.pipeline.steps.reply import policy_reasons
from app.schemas.audit import AuditResult, InputDoc
from app.schemas.core import LineDecision, MatchCandidate, MatchResult
from app.sie.client import sie
from app.state import IllegalTransitionError


@pytest.fixture
def audit_db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'audit.sqlite3'}")
    Base.metadata.create_all(engine)
    monkeypatch.setitem(SessionLocal.kw, "bind", engine)
    monkeypatch.setattr(settings, "offline_mode", "1")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    with SessionLocal() as session:
        sender = Transporter(code="SRR", name="Shree Ram Roadlines", phone="+919800001204",
                             preferred_lang="hi")
        contract = RateContract(name="Maharashtra lanes")
        rate = RateLine(code="RATE-PNQ-NSK-32FT", aliases=["Pune-Nsk", "PNQ-NSK"],
                        lane_from="Pune", lane_to="Nashik", vehicle_type="32ft",
                        base_rate=Decimal("18400"))
        session.add(sender)
        session.flush()
        contract.transporter_id = sender.id
        session.add(contract)
        session.flush()
        rate.contract_id = contract.id
        session.add(rate)
        session.flush()
        session.add_all([
            Shipment(lr_no=lr, truck_no="MH12AB1234", transporter_id=sender.id,
                     rate_line_id=rate.id, vehicle_type="32ft")
            for lr in ("458821", "458822")
        ])
        session.commit()
    yield
    engine.dispose()


def test_modes_and_offline_classification(monkeypatch):
    monkeypatch.delenv("OFFLINE_MODE", raising=False)
    assert Settings(_env_file=None, sie_api_key="").offline
    assert not Settings(_env_file=None, sie_api_key="key").offline
    assert Settings(_env_file=None, offline_mode="1", sie_api_key="key").offline
    assert not Settings(_env_file=None, offline_mode="0", sie_api_key="").offline
    assert kind_for("pod-scan.jpeg") == "pod_photo"
    assert kind_for("E-Way.pdf") == "eway_bill"
    assert kind_for("receipt_LR458821.jpg") == "lr_photo"
    assert kind_for("invoice.pdf") == "bill_pdf"
    assert kind_for("voice.ogg") == "voice_note"
    assert language("कृपया एलआर भेजें") == "hi"
    assert language("Bhai toll lagao") == "mixed"
    assert language("Please do send the receipt") == "en"


def test_regex_extractors():
    bill = parse_bill("Bill No.: SRR/2611/0457\nDate: 2026-11-29\n1 | Freight | LR No: 458821 | 18,400.00")
    assert (bill.bill_no, bill.lines[0].lr_no, bill.lines[0].amount) == (
        "SRR/2611/0457", "458821", Decimal("18400.00"),
    )
    assert not parse_bill("Freight truck MH 12 AB 1234").lines
    lr = parse_lr("LR No.: 45882l\nTruck: MH 12 AB 1234\nLane: Pune-Nsk 32ft")
    assert (lr.origin, lr.destination, lr.vehicle_type) == ("Pune", "Nsk", "32ft")
    assert normalize_truck(lr.truck_no) == normalize_truck("mh-12-AB-1234") == "MH12AB1234"
    pod = parse_pod("Gate in: 2026-11-26T18:30:00+05:30\nUnloaded at: 2026-11-27T12:30:00+05:30")
    assert (pod.unloaded_at - pod.gate_in_at).total_seconds() == 18 * 3600


@pytest.mark.parametrize(("score", "band"), [
    (0.85, MatchBand.HIGH), (0.60, MatchBand.MID), (0.599, MatchBand.LOW),
])
def test_match_bands(score, band):
    assert MatchResult.from_candidates([MatchCandidate(id="1", label="LR 1", score=score)]).band == band


def test_decision_rejects_rule_contradiction(monkeypatch):
    class FakeClient:
        def complete_json(self, system, user, schema, model):
            return schema(lines=[LineDecision(
                line_id="1", verdict=Verdict.APPROVE, explanation="Pay everything", confidence=1,
            )]), Usage()

    monkeypatch.setattr(settings, "offline_mode", "0")
    monkeypatch.setattr("app.llm.registry.resolve", lambda spec: (FakeClient(), "fake"))
    result = decide.run({"rule_results": [{
        "line_id": "1", "uncertain": False, "payable_amount": "0.00",
        "rules": [{"rule_id": "R-DUP-02", "passed": False, "facts": {}}],
    }]})
    assert result.output["decisions"][0]["verdict"] == Verdict.DISPUTE
    assert result.output["rejected_decisions"] == ["1"]


def test_guard_and_state():
    assert "accusation" in policy_reasons("This is fraud.", BillStatus.AUDITED)
    assert "payment_before_approval" in policy_reasons("We will pay tomorrow.", BillStatus.AUDITED)
    assert "payment_before_approval" not in policy_reasons("We will pay tomorrow.", BillStatus.APPROVED)
    assert "other_party_identifier" in policy_reasons(
        "Phone +91 9800001205", BillStatus.AUDITED, foreign=["+919800001205"],
    )
    assert "contradicting_verdict" in policy_reasons(
        "Line 1: APPROVE.", BillStatus.AUDITED, verdicts=[Verdict.HOLD],
    )
    assert act.audit_status(BillStatus.DRAFT, 0) == BillStatus.AUDITED
    assert act.audit_status(BillStatus.DRAFT, 1) == BillStatus.WAITING_ON_TRANSPORTER
    assert act.audit_status(BillStatus.WAITING_ON_TRANSPORTER, 0) == BillStatus.AUDITED
    with pytest.raises(IllegalTransitionError):
        act.audit_status(BillStatus.APPROVED, 0)


def make_excel(path, charge="Freight", lr=None, truck=None):
    book = Workbook()
    sheet = book.active
    sheet.append(["Bill No.", "SRR/2611/0457"])
    sheet.append(["Charge type", "LR No.", "Truck No.", "Amount (INR)"])
    sheet.append([charge, lr, truck, 18400])
    book.save(path)


def test_cli_case_with_sidecar(audit_db, tmp_path, monkeypatch, capsys):
    case = tmp_path / "example-case"
    sidecars = case / "input" / "_sidecar"
    sidecars.mkdir(parents=True)
    bill = sidecars.parent / "freight.pdf"
    bill.write_bytes(b"sample pdf for offline extraction")
    (sidecars / "freight.pdf.text.txt").write_text(
        "Bill No: SRR/2611/0457\n1 | Freight | LR No: 458821 | INR 18400.00", encoding="utf8",
    )
    (sidecars.parent / "chat.txt").write_text("कृपया बिल देखें।", encoding="utf8")
    (sidecars.parent / "lr_photo.jpg").write_bytes(b"sample LR photo")
    (sidecars / "lr_photo.jpg.text.txt").write_text("LR No: 458821\nVehicle Type: 32ft")
    monkeypatch.setattr(sys, "argv", ["app.cli", "audit", str(case), "--sender", "+919800001204"])
    main()
    output = json.loads(capsys.readouterr().out)
    result = AuditResult.model_validate(output)
    assert output["total_payable"] == "18400.00"
    assert result.case_id == case.name
    assert result.reply_lang == "hi"
    assert result.lines[0].matched_rate_line_code == "RATE-PNQ-NSK-32FT"
    assert result.lines[0].match_band == MatchBand.HIGH
    assert result.lines[0].verdict == Verdict.APPROVE
    assert result.lines[0].rule_ids == ["R-RATE-01"]
    assert result.messages[0].guard_passed
    assert result.needs_human_approval


@pytest.mark.parametrize("draft_kind", ["payment_promise", "hindi_greeting_typo"])
def test_online_uses_perception_ignores_sidecars_and_blocks_unsafe_replies(audit_db, tmp_path, monkeypatch, draft_kind):
    bill = tmp_path / "invoice.pdf"
    bill.write_bytes(b"raw pdf")
    sidecar = tmp_path / "_sidecar"
    sidecar.mkdir()
    (sidecar / "invoice.pdf.text.txt").write_text("sidecar must not be read")
    monkeypatch.setattr(settings, "offline_mode", "0")
    classified = []
    guarded = []

    def read(raw):
        assert raw == b"raw pdf"
        return "Online invoice text\nFreight | LR 458821 | 18,400.00"

    def classify(text, labels):
        classified.append(text)
        return [{"label": "bill_pdf", "score": 0.98}]

    def guard(body, *, payment_authorized):
        assert not payment_authorized
        guarded.append(body)
        return {"safe": False, "reasons": ["test_rejection"]}

    class FakeClient:
        def complete_json(self, system, user, schema, model):
            if schema.__name__ == "BillExtract":
                assert user.startswith("Online invoice text\n")
                return schema(lines=[{
                    "charge_type": "freight", "amount": "18400", "lr_no": "458821",
                }]), Usage()
            if schema.__name__ == "Decisions":
                return schema(lines=[
                    {**line, "explanation": line["verified_explanation"], "confidence": 1}
                    for line in json.loads(user)
                ]), Usage()
            if draft_kind == "hindi_greeting_typo":
                return schema(bodies=["नमसते,\n" + json.loads(user)[0]]), Usage()
            return schema(bodies=["We will pay you tomorrow."]), Usage()

    monkeypatch.setattr(sie, "doc_to_markdown", read)
    monkeypatch.setattr(sie, "classify", classify)
    monkeypatch.setattr(sie, "pii", lambda body: [])
    monkeypatch.setattr(sie, "translate", lambda *a: pytest.fail("Translation was called"))
    monkeypatch.setattr(sie, "guard", guard)
    monkeypatch.setattr("app.llm.registry.resolve", lambda spec: (FakeClient(), "fake"))
    result = audit_documents([InputDoc(path=str(bill))], "+919800001204")
    assert "Online invoice text" in classified[0]
    assert "sidecar" not in classified[0]
    assert result.lines[0].verdict == Verdict.APPROVE
    assert len(guarded) == 1
    assert "₹18,400.00" in guarded[0]
    assert guarded[0].startswith("नमस्ते,\n") == (draft_kind == "hindi_greeting_typo")
    assert result.messages[0].guard_reasons == ["test_rejection"]
    assert not result.messages[0].guard_passed


def test_simulator_grouping_override_and_approval(audit_db, tmp_path, monkeypatch):
    monkeypatch.setenv("OFFLINE_MODE", "1")
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.15, raising=False)
    workbook = tmp_path / "bill.xlsx"
    make_excel(workbook, charge="Toll", truck="MH 12 AB 1234")
    assert parse_excel(workbook).lines[0].charge_type == "toll"
    phone = "+919800001204"
    with TestClient(app) as client:
        first = client.post("/api/simulator/messages", data={"phone": phone, "text": "Bhai toll lagao"})
        assert first.status_code == 200
        second = client.post("/api/simulator/messages", data={"phone": phone}, files={
            "file": ("bill.xlsx", workbook.read_bytes(),
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        })
        assert second.status_code == 200
        assert first.json()["status"] == second.json()["status"] == "queued"
        assert first.json()["bill_id"] == second.json()["bill_id"]
        assert first.json()["run_id"] == second.json()["run_id"]
        wait_for_audit(client, first.json()["bill_id"])
        bills = client.get("/api/bills").json()
        assert len(bills) == 1
        url = f"/api/bills/{bills[0]['id']}"
        detail = client.get(url).json()
        assert detail["status"] == BillStatus.WAITING_ON_TRANSPORTER
        assert detail["lines"][0]["match_band"] == MatchBand.MID
        assert detail["lines"][0]["payable_amount"] is None
        assert len(detail["lines"][0]["match_candidates"]) == 2
        assert detail["reply_lang"] == "hi"
        summary, question = detail["messages"]
        assert summary["status"] == question["status"] == "sent"
        assert summary["body"].splitlines()[-1].endswith(detail["public_url"])
        assert all(part in question["body"] for part in ("LR 458821", "LR 458822", "MH12AB1234"))
        token = detail["public_url"].rsplit("/", 1)[-1]
        public = client.get(f"/api/public/bills/{token}").json()
        assert public["reply_lang"] == "hi"
        assert public["open_questions"] == 1
        assert "458821" in public["lines"][0]["reason"]
        assert client.get(f"/api/public/bills/{token}bad").status_code == 404
        assert bills[0]["verdict_counts"] == dict(APPROVE=0, REDUCE=0, DISPUTE=0, HOLD=0, ASK=1)
        assert bills[0]["open_questions"] == 1
        assert bills[0]["reply_lang"] == "hi"
        assert client.get("/api/transporters").json()[0]["code"] == "SRR"
        assert client.get(next(d["url"] for d in detail["documents"] if d["kind"] == "bill_excel")).content == workbook.read_bytes()
        assert detail["extracted_fields"][0]["evidence"]["evidence_id"]
        assert client.post(f"{url}/submit-approval").status_code == 409
        assert client.post(f"{url}/approve", json={"approver": "Controller"}).status_code == 409
        patch = client.patch(f"{url}/lines/1", json={
            "verdict": "REDUCE", "payable_amount": "1500.00", "note": "Checked the toll receipt.", "by": "Controller",
        })
        assert patch.json()["status"] == BillStatus.AUDITED
        override, = patch.json()["overrides"]
        assert {k: override[k] for k in ("line_no", "verdict", "payable_amount", "note", "by")} == {
            "line_no": 1, "verdict": "REDUCE", "payable_amount": "1500.00",
            "note": "Checked the toll receipt.", "by": "Controller",
        }
        assert "Checked the toll receipt" not in client.get(f"/api/public/bills/{token}").text
        assert client.post(f"{url}/submit-approval").json()["status"] == BillStatus.PENDING_APPROVAL
        before = client.get(f"/api/simulator/conversations/{phone}").json()
        assert {m["direction"] for m in before} == {"in", "out"}
        assert all("भुगतान स्वीकृत" not in (m["body"] or "") for m in before)
        approval = client.post(f"{url}/approve", json={"approver": "Controller"})
        assert approval.json()["status"] == BillStatus.APPROVED
        after = client.get(f"/api/simulator/conversations/{phone}").json()
        assert len(after) == len(before) + 1
        assert after[-1]["status"] == "sent"
        assert [m["seq"] for m in after] == sorted({m["seq"] for m in after})
        assert next(m["attachment"] for m in after if m["attachment"])["name"] == "bill.xlsx"
        assert "₹1,500.00" in after[-1]["body"]
        assert client.post(f"{url}/approve", json={"approver": "Controller"}).status_code == 409
    with SessionLocal() as session:
        assert session.scalar(select(func.count()).select_from(Approval)) == 1
        assert session.scalar(select(Approval.amount)) == Decimal("1500.00")
        assert session.scalar(select(LineOverride.before))["verdict"] == Verdict.ASK


def wait_for_audit(client, bill_id):
    """Wait for the debounced run to finish without touching the shared test DB meanwhile."""
    deadline = monotonic() + 10
    while monotonic() < deadline:
        if ingest.idle():
            return client.get(f"/api/bills/{bill_id}").json()
        sleep(0.02)
    pytest.fail("Audit did not complete")
