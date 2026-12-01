"""Task A4: PII allowlist, guard outcomes, release, debounce, language, ordering, public view."""

from decimal import Decimal
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import ingest
from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus, Verdict
from app.main import app
from app.models import Bill, Evidence, Message, RunStep
from app.pipeline.steps import reply
from app.pipeline.steps.reply import (
    allowed_identifiers,
    candidate_question,
    guard,
    reply_language,
    squash,
)
from app.public_link import make_token, parse_token, public_url
from app.schemas.audit import AuditLine, AuditResult
from app.schemas.core import MatchCandidate
from app.sie.client import parse_guard_output, sie
from tests.test_audit_pipeline import audit_db, make_excel  # noqa: F401  (fixture)

PHONE = "+919800001204"
OTHER_PHONE = "+91 98000 01205"
OTHER_GSTIN = "27ZZZZZ9999Z1Z5"


def audit_with(bill_no="SRR/2611/0457", lang="en", **line_kwargs) -> AuditResult:
    line = AuditLine(
        line_no=1, charge_type="freight", billed_amount=Decimal("18400"),
        payable_amount=Decimal("18400"), verdict=Verdict.APPROVE, lr_no="458821", **line_kwargs,
    )
    return AuditResult(bill_no=bill_no, reply_lang=lang, lines=[line],
                       total_billed=Decimal("18400"), total_payable=Decimal("18400"))


@pytest.fixture
def online_guard(monkeypatch):
    """Online guard with a fake PII model that flags the given spans."""
    monkeypatch.setattr(settings, "offline_mode", "0")
    state = {"guard": {"safe": True, "reasons": []}, "pii": []}
    monkeypatch.setattr(sie, "guard", lambda body, *, payment_authorized: state["guard"])
    monkeypatch.setattr(sie, "pii", lambda body: [
        {"label": label, "text": text} for label, text in state["pii"] if text in body
    ])
    return state


def check(body, audit, **kw):
    return guard(body, "summary", audit.reply_lang, BillStatus.DRAFT, expected=body, foreign=[],
                 sender=PHONE, verdicts=[Verdict.APPROVE], allow=allowed_identifiers(audit), **kw)


def test_invoice_number_flagged_as_bank_account_passes(online_guard):
    audit = audit_with()
    online_guard["pii"] = [("bank account number", "SRR/2611/0457")]
    message = check("Freight bill SRR/2611/0457 audit. Total billed ₹18,400.00.", audit)
    assert message.guard_passed and not message.guard_reasons


def test_other_parties_identifiers_still_block(online_guard):
    audit = audit_with()
    online_guard["pii"] = [("phone number", OTHER_PHONE)]
    phone = check(f"Freight bill SRR/2611/0457. Call {OTHER_PHONE}.", audit)
    assert not phone.guard_passed and "sie_pii_identifier" in phone.guard_reasons
    online_guard["pii"] = [("GSTIN", OTHER_GSTIN)]
    gstin = check(f"Freight bill SRR/2611/0457. GSTIN {OTHER_GSTIN}.", audit)
    assert not gstin.guard_passed and "sie_pii_identifier" in gstin.guard_reasons
    # An unrelated account number next to the invoice number is not covered by the allowlist.
    online_guard["pii"] = [("bank account number", "SRR/2611/0457 98765432109")]
    mixed = check("Bill SRR/2611/0457 98765432109.", audit)
    assert "sie_pii_identifier" in mixed.guard_reasons


def test_allowlist_covers_lr_truck_rate_amounts_dates_and_link(online_guard):
    link = public_url("a" * 32)
    candidates = [MatchCandidate(id="1", label="LR 458821 · MH12AB1234", score=0.75)]
    audit = audit_with(match_candidates=candidates, matched_rate_line_code="RATE-PNQ-NSK-32FT")
    allow = allowed_identifiers(audit, {"1": {"rules": [{"facts": {
        "gate_in_at": "2026-11-26T18:30:00+05:30"}}]}}, extra=[link])
    for value in ("458821", "MH 12 AB 1234", "RATE-PNQ-NSK-32FT", "₹18,400.00",
                  "26/11/2026 18:30", link, link.rsplit("/", 1)[-1][5:40]):
        assert reply.pii_allowed(value, allow), value
    assert not reply.pii_allowed("9800001205", allow)
    assert squash("SRR/2611/0457") == "SRR26110457"


def test_pii_failure_stays_fail_closed(online_guard, monkeypatch):
    def broken(body):
        raise RuntimeError("down")

    monkeypatch.setattr(sie, "pii", broken)
    message = check("Freight bill SRR/2611/0457.", audit_with())
    assert not message.guard_passed and "sie_pii_unavailable" in message.guard_reasons


@pytest.mark.parametrize(("verdict", "passed", "review", "reasons"), [
    ("Safe", True, False, []),
    ("Controversial", False, True, ["guard_controversial"]),
    ("Unsafe", False, False, ["guard_unsafe"]),
])
def test_guard_verdicts_map_to_message_outcomes(online_guard, verdict, passed, review, reasons):
    online_guard["guard"] = parse_guard_output(f"Safety: {verdict}")
    message = check("Freight bill SRR/2611/0457 audit.", audit_with())
    assert (message.guard_passed, message.needs_review, message.guard_reasons) == (
        passed, review, reasons)


def test_controversial_with_another_reason_is_blocked(online_guard):
    online_guard["guard"] = parse_guard_output("Safety: Controversial")
    message = check("This is fraud. Bill SRR/2611/0457.", audit_with())
    assert not message.needs_review and "accusation" in message.guard_reasons


def test_reply_language_follows_the_latest_sender_message():
    assert reply_language(["en", "hi"], "en") == "hi"
    assert reply_language(["hi", "en"], "hi") == "en"
    assert reply_language(["mixed"], "en") == "hi"
    assert reply_language([], "hi") == "hi"
    assert reply_language([], None) == "en"


def toll_audit(lang):
    candidates = [MatchCandidate(id="1", label="LR 458821 · MH12AB1234", score=0.75),
                  MatchCandidate(id="2", label="LR 458904 · MH12AB1234", score=0.75)]
    return AuditResult(
        bill_no="SRR/2611/0457", reply_lang=lang, total_billed=Decimal("1000"),
        lines=[AuditLine(line_no=1, charge_type="toll", description="Return toll",
                         billed_amount=Decimal("1000"), verdict=Verdict.ASK,
                         match_candidates=candidates)],
    )


def test_ask_question_names_the_candidate_shipments():
    rows = {"1": {"rules": [], "uncertain": True}}
    (_, summary), (kind, hindi) = reply.templates(toll_audit("hi"), rows)
    assert kind == "question"
    assert hindi == ("मद 1 (वापसी टोल ₹1,000.00): गाड़ी MH12AB1234 के इस हफ़्ते दो ट्रिप हैं: "
                     "LR 458821 या LR 458904? कृपया सही LR बताएं।")
    (_, _), (_, english) = reply.templates(toll_audit("en"), rows)
    assert english == ("Line 1 (Return toll ₹1,000.00): Truck MH12AB1234 made two trips this week: "
                       "LR 458821 or LR 458904? Please tell us the correct LR.")
    assert not reply.policy_reasons(hindi, BillStatus.DRAFT, hindi)
    line = AuditLine(line_no=1, charge_type="toll", billed_amount=Decimal("1"), verdict=Verdict.ASK)
    assert candidate_question(line, True) is None


def test_public_token_roundtrip_and_tampering():
    token = make_token("b" * 32)
    assert parse_token(token) == "b" * 32
    assert token.startswith("b" * 32 + ".")
    for bad in (token + "x", "c" * 32 + "." + token.split(".")[1], "nodot", "", ".", "b" * 32 + "."):
        assert parse_token(bad) is None


def wait_idle():
    deadline = monotonic() + 10
    while monotonic() < deadline:
        if ingest.idle():
            return
        sleep(0.02)
    pytest.fail("Inbound run did not finish")


def post_burst(client, tmp_path, phone=PHONE):
    workbook = tmp_path / "bill.xlsx"
    make_excel(workbook, charge="Toll", truck="MH 12 AB 1234")
    first = client.post("/api/simulator/messages", data={"phone": phone, "text": "Bhai toll lagao"})
    second = client.post("/api/simulator/messages", data={"phone": phone}, files={"file": (
        "bill.xlsx", workbook.read_bytes(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    return first.json(), second.json()


def test_burst_is_one_bill_one_run_with_ordered_conversation(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.2)
    with TestClient(app) as client:
        first, second = post_burst(client, tmp_path)
        assert first["runs_after_seconds"] == 0.2
        assert (first["bill_id"], first["run_id"]) == (second["bill_id"], second["run_id"])
        # The run has not started yet: the files were stored but nothing is audited.
        assert not ingest.idle()
        wait_idle()
        assert len(client.get("/api/bills").json()) == 1
        conversation = client.get(f"/api/simulator/conversations/{PHONE}").json()
        seqs = [m["seq"] for m in conversation]
        assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
        assert [m["direction"] for m in conversation][:2] == ["in", "in"]
        assert conversation[1]["attachment"] == {
            "name": "bill.xlsx", "mime": conversation[1]["attachment"]["mime"],
            "url": conversation[1]["media_uri"],
        }
        assert conversation[0]["attachment"] is None
        assert {m["status"] for m in conversation if m["direction"] == "out"} == {"sent"}
    with SessionLocal() as session:
        assert session.scalar(select(func.count(func.distinct(RunStep.run_id)))) == 1


def test_a_message_after_the_quiet_window_reruns_the_same_bill(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first, _ = post_burst(client, tmp_path)
        wait_idle()
        later = client.post("/api/simulator/messages", data={"phone": PHONE, "text": "ok"}).json()
        wait_idle()
        assert later["bill_id"] == first["bill_id"] and later["run_id"] != first["run_id"]
        assert len(client.get("/api/bills").json()) == 1


def test_release_only_from_needs_review_and_records_who(audit_db, monkeypatch):  # noqa: F811
    with SessionLocal() as session:
        bill = Bill(source_phone=PHONE.lstrip("+"), received_via="simulator", status=BillStatus.AUDITED)
        session.add(bill)
        session.flush()
        rows = {
            status: Message(direction="OUT", channel="simulator", phone=PHONE.lstrip("+"),
                            bill_id=bill.id, lang="en", body=f"Message {status}", status=status,
                            kind="summary", guard_result={"passed": False, "reasons": [
                                "guard_controversial" if status == "needs_review" else "guard_unsafe"]})
            for status in ("needs_review", "blocked", "sent", "draft")
        }
        session.add_all(rows.values())
        session.commit()
        ids = {status: row.id for status, row in rows.items()}
    with TestClient(app) as client:
        for status in ("blocked", "sent", "draft"):
            assert client.post(f"/api/messages/{ids[status]}/release",
                               json={"approver": "Controller"}).status_code == 409
        assert client.post("/api/messages/nope/release", json={"approver": "A"}).status_code == 404
        assert client.post(f"/api/messages/{ids['needs_review']}/release", json={}).status_code == 422
        released = client.post(f"/api/messages/{ids['needs_review']}/release",
                               json={"approver": "Controller"})
        assert released.status_code == 200
        body = released.json()
        assert (body["status"], body["released_by"], body["guard_reasons"]) == (
            "sent", "Controller", ["guard_controversial"])
        assert client.post(f"/api/messages/{ids['needs_review']}/release",
                           json={"approver": "Controller"}).status_code == 409
        sent = {m["body"] for m in client.get(f"/api/simulator/conversations/{PHONE}").json()}
        assert "Message needs_review" in sent and "Message blocked" not in sent
    with SessionLocal() as session:
        assert session.get(Message, ids["blocked"]).status == "blocked"


def test_bill_views_expose_counts_overrides_transcripts_and_public_page(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first, _ = post_burst(client, tmp_path)
        wait_idle()
        bill_id = first["bill_id"]
        item, = client.get("/api/bills").json()
        assert item["verdict_counts"] == {"APPROVE": 0, "REDUCE": 0, "DISPUTE": 0, "HOLD": 0, "ASK": 1}
        assert (item["open_questions"], item["reply_lang"]) == (1, "hi")
        assert (item["savings"], item["held"]) == ("0.00", "0.00")
        detail = client.get(f"/api/bills/{bill_id}").json()
        assert detail["overrides"] == [] and detail["transcripts"] == []
        summary, question = detail["messages"]
        assert set(summary) >= {"id", "seq", "kind", "lang", "body", "status", "guard_reasons",
                                "released_by", "created_at"}
        assert (summary["kind"], question["kind"]) == ("summary", "question")
        assert summary["seq"] < question["seq"] and summary["status"] == "sent"
        assert question["body"].startswith("मद 1 (")
        assert detail["public_url"] == public_url(bill_id)
        token = detail["public_url"].rsplit("/", 1)[-1]
        page = client.get(f"/api/public/bills/{token}").json()
        assert set(page) == {"bill_no", "transporter_name", "status", "reply_lang", "total_billed",
                             "total_payable", "open_questions", "lines"}
        assert set(page["lines"][0]) == {"line_no", "charge_type", "description", "lr_no", "title_en",
                                         "title_hi", "billed_amount", "payable_amount", "verdict", "reason", "reason_en", "reason_hi"}
        line = page["lines"][0]
        assert line["reason"] == line["reason_hi"] and "सही" in line["reason_hi"]
        assert "correct LR" in line["reason_en"]
        assert all("458821" in line[field] for field in ("reason_en", "reason_hi"))
        assert page["lines"][0]["verdict"] == "ASK" and page["lines"][0]["payable_amount"] is None
        # Override: the internal note never reaches the transporter.
        url = f"/api/bills/{bill_id}"
        client.patch(f"{url}/lines/1", json={
            "verdict": "APPROVE", "payable_amount": "900.00", "note": "Internal: toll slip looked altered",
            "by": "Asha"})
        override, = client.get(url).json()["overrides"]
        assert (override["line_no"], override["verdict"], override["payable_amount"], override["by"]) == (
            1, "APPROVE", "900.00", "Asha")
        assert override["at"]
        public = client.get(f"/api/public/bills/{token}")
        line = public.json()["lines"][0]
        assert line["reason"] == line["reason_hi"] == "समीक्षा के बाद राशि कम की गई है।"
        assert line["reason_en"] == "The amount was reduced after review."
        assert "altered" not in public.text and "Internal" not in public.text
        item, = client.get("/api/bills").json()
        reduced = Decimal(item["total_billed"]) - Decimal("900.00")
        assert reduced > 0
        assert (item["savings"], item["held"]) == (str(reduced), "0.00")

        assert client.patch(f"{url}/lines/1", json={
            "verdict": "HOLD", "payable_amount": "900.00", "note": "Waiting for receipt",
        }).status_code == 200
        item, = client.get("/api/bills").json()
        assert (item["savings"], item["held"]) == ("0.00", str(reduced))
        assert client.get(f"/api/public/bills/{token}x").status_code == 404
        assert client.post(f"/api/public/bills/{token}x/files",
                           files={"file": ("a.txt", b"x", "text/plain")}).status_code == 404
        transporters = client.get("/api/transporters").json()
        assert transporters[0].keys() == {
            "id", "code", "name", "phone", "preferred_lang", "bills", "open_issues", "savings",
            "held", "awaiting_info",
        }


def test_public_upload_adds_evidence_and_reruns(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first, _ = post_burst(client, tmp_path)
        wait_idle()
        token = make_token(first["bill_id"])
        with SessionLocal() as session:
            before = session.scalar(select(func.count()).select_from(Evidence))
        response = client.post(f"/api/public/bills/{token}/files",
                               files={"file": ("slip.txt", b"LR No: 458821\nTruck: MH12AB1234",
                                               "text/plain")})
        assert response.status_code == 200
        assert response.json()["status"] == "queued" and response.json()["run_id"]
        wait_idle()
        bad_type = client.post(f"/api/public/bills/{token}/files",
                               files={"file": ("x.exe", b"MZ", "application/x-msdownload")})
        assert bad_type.status_code == 415
        with SessionLocal() as session:
            assert session.scalar(select(func.count()).select_from(Evidence)) == before + 1
        assert len(client.get("/api/bills").json()) == 1


def test_transcript_segments_and_words_are_served(audit_db):  # noqa: F811
    with SessionLocal() as session:
        bill = Bill(source_phone=PHONE.lstrip("+"), received_via="simulator")
        session.add(bill)
        session.flush()
        session.add(Evidence(
            bill_id=bill.id, kind="voice_note", lang="hi", text="दो दिन रुके",
            transcript_segments=[{"start": 0.0, "end": 2.5, "text": " दो दिन रुके "}],
            transcript_words=[{"start": 0.0, "end": 0.8, "word": "दो"}],
        ))
        session.commit()
        bill_id = bill.id
    with TestClient(app) as client:
        transcript, = client.get(f"/api/bills/{bill_id}").json()["transcripts"]
    assert transcript["lang"] == "hi" and transcript["text"] == "दो दिन रुके"
    assert transcript["segments"] == [{"t_start": 0.0, "t_end": 2.5, "text": "दो दिन रुके"}]
    assert transcript["words"] == [{"t_start": 0.0, "t_end": 0.8, "text": "दो"}]


def test_money_message_only_after_approval(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first, _ = post_burst(client, tmp_path)
        wait_idle()
        url = f"/api/bills/{first['bill_id']}"
        client.patch(f"{url}/lines/1", json={
            "verdict": "REDUCE", "payable_amount": "1500.00", "note": "Checked the slip."})
        before = client.get(url).json()["messages"]
        assert not any("1500.00" in m["body"] for m in before)
        assert client.post(f"{url}/submit-approval").status_code == 200
        assert len(client.get(url).json()["messages"]) == len(before)
        approved = client.post(f"{url}/approve", json={"approver": "Controller"}).json()
        confirmation = approved["messages"][-1]
        assert confirmation["status"] == "sent" and "1,500.00" in confirmation["body"]
        assert approved["status"] == BillStatus.APPROVED
