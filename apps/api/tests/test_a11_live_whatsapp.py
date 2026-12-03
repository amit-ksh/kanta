"""Task A11: guard override for templated requests, delivery receipts, test sender map."""

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus, Direction, Verdict
from app.main import app
from app.models import Bill, Message, Transporter
from app.pipeline.steps.reply import guard, is_templated
from app.senders import transporter_for_phone
from app.sie.client import parse_guard_output, sie
from tests.test_audit_pipeline import audit_db  # noqa: F401  (fixture)

HI = "कृपया एलआर नंबर या संबंधित दस्तावेज़ भेजें।"
EN = "Please send the LR number or POD."


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(settings, "offline_mode", "0")
    state = {"guard": parse_guard_output("Safety: Controversial")}
    monkeypatch.setattr(sie, "guard", lambda body, *, payment_authorized: state["guard"])
    monkeypatch.setattr(sie, "pii", lambda body: [])
    return state


def run_guard(body, expected=None, **kw):
    return guard(body, "question", "en", BillStatus.DRAFT, expected=expected or body, foreign=[],
                 sender="919800000000", verdicts=[Verdict.ASK], templated=is_templated(
                     body, expected or body), **kw)


@pytest.mark.parametrize("body", [HI, EN])
def test_controversial_templated_request_is_sent_and_audited(online, body):
    message = run_guard(body)
    assert message.guard_passed and not message.needs_review
    assert message.guard_override == "templated_request"


def test_unsafe_templated_request_stays_blocked(online):
    online["guard"] = parse_guard_output("Safety: Unsafe")
    message = run_guard(EN)
    assert not message.guard_passed and not message.needs_review
    assert message.guard_reasons == ["guard_unsafe"] and message.guard_override is None


def test_controversial_free_text_needs_review(online):
    body = f"{EN} Thanks a lot, the weather is lovely."
    assert not is_templated(body, EN)
    message = guard(body, "question", "en", BillStatus.DRAFT, expected=body, foreign=[],
                    sender="919800000000", verdicts=[Verdict.ASK], templated=is_templated(body, EN))
    assert not message.guard_passed and message.needs_review and message.guard_override is None


# ---- delivery receipts ----
SECRET = "test-secret"


def post_status(client, status, wamid="wamid.X1", errors=None):
    st = {"id": wamid, "status": status, "timestamp": "1764000000", "recipient_id": "919800000000"}
    if errors:
        st["errors"] = errors
    body = json.dumps({"entry": [{"changes": [{"value": {"statuses": [st]}}]}]}).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": sig})


@pytest.fixture
def sent_message(audit_db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "wa_app_secret", SECRET)
    with SessionLocal() as s:
        s.add(Message(id="m1", direction=Direction.OUT, channel="whatsapp", phone="919800000000",
                      body="hi", status="sent", wa_message_id="wamid.X1"))
        s.commit()
    return TestClient(app)


def row():
    with SessionLocal() as s:
        return s.get(Message, "m1")


def test_failed_status_marks_delivery_failed_with_error(sent_message):
    err = [{"code": 131031, "title": "Business Account locked", "message": "locked"}]
    assert post_status(sent_message, "failed", errors=err).status_code == 200
    m = row()
    assert m.status == "delivery_failed"
    assert m.delivery_error["code"] == 131031 and m.delivery_error["title"] == "Business Account locked"


def test_delivered_sets_timestamp_and_is_not_downgraded(sent_message):
    post_status(sent_message, "delivered")
    assert row().delivered_at is not None and row().status == "sent"
    post_status(sent_message, "failed", errors=[{"code": 1, "title": "x"}])
    assert row().status == "sent" and row().delivery_error is None
    post_status(sent_message, "read")
    assert row().read_at is not None


def test_unknown_wamid_ignored_and_signature_still_checked(sent_message):
    assert post_status(sent_message, "failed", wamid="wamid.NOPE").status_code == 200
    assert row().status == "sent"
    r = sent_message.post("/webhooks/whatsapp", content=b'{"entry": []}',
                          headers={"X-Hub-Signature-256": "sha256=bad"})
    assert r.status_code == 403


# ---- tester sender map ----
def test_sender_map_resolves_fake_number_with_or_without_plus(audit_db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "wa_test_sender_map", "+919123456789=SRR, 911111111111=NOPE")
    with SessionLocal() as s:
        for number in ("919123456789", "+919123456789"):
            assert transporter_for_phone(s, number).code == "SRR"
        assert transporter_for_phone(s, "919800001204").code == "SRR"  # normal phone match
        assert transporter_for_phone(s, "911111111111") is None
        assert s.query(Transporter).count() == 1 and s.query(Bill).count() == 0
