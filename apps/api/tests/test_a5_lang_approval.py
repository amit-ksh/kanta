"""Task A5: reply language by arrival order, grouping rules, ask answers, approval message."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus, Verdict
from app.main import app
from app.models import Bill
from app.pipeline.steps.reply import approval_message
from app.schemas.audit import AuditLine, AuditResult
from tests.test_a4_backend import PHONE, wait_idle
from tests.test_audit_pipeline import audit_db, make_excel  # noqa: F401  (fixture)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HINDI = "नमस्ते, बिल और एलआर भेज दिया है"
HINDI_VOICE = "नमस्ते भाई, टोल लगा दीजिए"


def send(client, text=None, file=None, phone=PHONE):
    files = {"file": file} if file else None
    return client.post("/api/simulator/messages", data={"phone": phone, **({"text": text} if text else {})},
                       files=files).json()


def bill_file(tmp_path, **kw):
    workbook = tmp_path / "bill.xlsx"
    make_excel(workbook, charge="Toll", truck="MH 12 AB 1234", **kw)
    return ("bill.xlsx", workbook.read_bytes(), XLSX)


def lang_of(client, bill_id):
    return client.get(f"/api/bills/{bill_id}").json()["reply_lang"]


def test_file_then_hindi_text_in_one_burst_replies_in_hindi(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        send(client, file=bill_file(tmp_path))
        second = send(client, HINDI)
        wait_idle()
        assert lang_of(client, second["bill_id"]) == "hi"
        body = client.get(f"/api/bills/{second['bill_id']}").json()["messages"][0]["body"]
        assert "बिल" in body


def test_english_text_after_file_replies_in_english(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        send(client, file=bill_file(tmp_path))
        second = send(client, "Please check the toll on this bill")
        wait_idle()
        assert lang_of(client, second["bill_id"]) == "en"


def test_latest_of_hindi_voice_then_english_text_wins(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        send(client, file=bill_file(tmp_path))
        send(client, file=("voice_note.script.txt", HINDI_VOICE.encode(), "text/plain"))
        last = send(client, "Please check the toll on this bill")
        wait_idle()
        assert lang_of(client, last["bill_id"]) == "en"


def test_same_text_sent_again_counts_as_latest(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        send(client, HINDI)
        send(client, "Please check the toll on this bill")
        last = send(client, HINDI)
        send(client, file=bill_file(tmp_path))
        wait_idle()
        assert lang_of(client, last["bill_id"]) == "hi"


def test_message_to_audited_bill_starts_a_new_bill(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first = send(client, file=bill_file(tmp_path))
        wait_idle()
        with SessionLocal() as session:
            session.get(Bill, first["bill_id"]).status = BillStatus.AUDITED
            session.commit()
        later = send(client, HINDI)
        wait_idle()
        assert later["bill_id"] != first["bill_id"]
        assert lang_of(client, later["bill_id"]) == "hi"
        assert len(client.get("/api/bills").json()) == 2


def test_answer_to_ask_joins_the_waiting_bill_and_resolves_it(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first = send(client, "Bhai toll lagao", file=bill_file(tmp_path))
        wait_idle()
        assert client.get(f"/api/bills/{first['bill_id']}").json()["status"] == BillStatus.WAITING_ON_TRANSPORTER
        with SessionLocal() as session:
            session.get(Bill, first["bill_id"]).created_at = datetime.now(UTC) - timedelta(hours=3)
            session.commit()
        wrong = send(client, "LR 999999 है")
        wait_idle()
        assert wrong["bill_id"] == first["bill_id"]
        still_waiting = client.get(f"/api/bills/{first['bill_id']}").json()
        assert still_waiting["status"] == BillStatus.WAITING_ON_TRANSPORTER
        assert still_waiting["lines"][0]["verdict"] == Verdict.ASK
        questions = [msg for msg in still_waiting["messages"] if msg["kind"] == "question"]
        assert len(questions) == 2 and questions[-1]["status"] == "sent"
        assert all(lr in questions[-1]["body"] for lr in ("458821", "458822"))

        answer = send(client, "LR 458822 है")
        wait_idle()
        assert answer["bill_id"] == first["bill_id"] and answer["run_id"] != first["run_id"]
        detail = client.get(f"/api/bills/{first['bill_id']}").json()
        assert len(client.get("/api/bills").json()) == 1
        assert detail["lines"][0]["matched_shipment_lr"] == "458822"
        assert detail["messages"][-1]["kind"] == "summary"
        assert detail["messages"][-1]["lang"] == "hi"
        assert detail["messages"][-1]["status"] == "sent"
        assert detail["lines"][0]["verdict"] in {Verdict.APPROVE, Verdict.REDUCE}
        assert detail["status"] == BillStatus.AUDITED


def approval_audit(lang, payable):
    line = AuditLine(
        line_no=1, charge_type="toll", billed_amount=Decimal("1500"), payable_amount=Decimal(payable),
        verdict=Verdict.APPROVE if Decimal(payable) else Verdict.DISPUTE, lr_no="458821",
    )
    return AuditResult(bill_no="SRR/2611/0457", reply_lang=lang, lines=[line],
                       total_billed=Decimal("1500"), total_payable=Decimal(payable))


def test_approval_message_variants(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "1")
    cases = {
        ("en", "1500"): "Payment of ₹1,500.00 for freight bill SRR/2611/0457 is approved.",
        ("hi", "1500"): "बिल SRR/2611/0457 के लिए ₹1,500.00 का भुगतान स्वीकृत है।",
        ("en", "0"): "Your freight bill SRR/2611/0457 has been reviewed. Nothing is payable for the listed lines.",
        ("hi", "0"): "बिल SRR/2611/0457 की समीक्षा हो गई है। सूचीबद्ध मदों के लिए कोई राशि देय नहीं है।",
    }
    for (lang, payable), expected in cases.items():
        message = approval_message(approval_audit(lang, payable), [], PHONE.lstrip("+"))
        assert message.body == expected and not message.needs_review, (lang, payable, message.guard_reasons)
        if payable == "0":
            assert "approved" not in message.body.lower() and "स्वीकृत" not in message.body
