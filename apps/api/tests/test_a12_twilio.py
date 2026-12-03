"""Task A12: Twilio WhatsApp sandbox channel (httpx mocked)."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.channels import SimulatorChannel, TwilioWhatsAppChannel, WhatsAppCloudChannel, get_channel
from app.channels import twilio as twilio_mod
from app.config import settings
from app.db import SessionLocal
from app.enums import Direction
from app.main import app
from app.models import Message
from app.pipeline.steps import act
from app.routers import twilio as router_mod
from app.senders import transporter_for_phone
from tests.test_audit_pipeline import audit_db  # noqa: F401  (fixture)

TOKEN = "tok-secret"
HOOK = "https://demo.ngrok.app/webhooks/twilio"


@pytest.fixture
def cfg(monkeypatch):
    monkeypatch.setattr(settings, "twilio_account_sid", "ACtest")
    monkeypatch.setattr(settings, "twilio_auth_token", TOKEN)
    monkeypatch.setattr(settings, "twilio_whatsapp_from", "whatsapp:+14155238886")
    monkeypatch.setattr(settings, "twilio_webhook_url", HOOK)


BASE = {"MessageSid": "SM1", "From": "whatsapp:+919800001204", "To": "whatsapp:+14155238886", "ProfileName": "Ram"}


def parse(**extra):
    return TwilioWhatsAppChannel().parse_inbound({**BASE, **extra})


def test_parse_text():
    [m] = parse(Body="bill bhej raha hoon", NumMedia="0")
    assert (m.wa_message_id, m.from_phone, m.type, m.text) == ("SM1", "919800001204", "text", "bill bhej raha hoon")
    assert m.media_id is None


def test_parse_image_with_caption_pdf_audio():
    [m] = parse(Body="LR photo", NumMedia="1", MediaUrl0="https://api.twilio.com/m/1", MediaContentType0="image/jpeg")
    assert (m.type, m.text, m.media_id, m.mime, m.wa_message_id) == (
        "image", "LR photo", "https://api.twilio.com/m/1", "image/jpeg", "SM1")
    [m] = parse(Body="", NumMedia="1", MediaUrl0="u", MediaContentType0="application/pdf")
    assert m.type == "document" and m.text is None
    [m] = parse(NumMedia="1", MediaUrl0="u", MediaContentType0="audio/ogg")
    assert m.type == "audio"


def test_parse_multiple_media_one_message_each():
    msgs = parse(Body="two files", NumMedia="2", MediaUrl0="u0", MediaContentType0="application/pdf",
                 MediaUrl1="u1", MediaContentType1="image/png")
    assert [m.wa_message_id for m in msgs] == ["SM1-0", "SM1-1"]
    assert [m.type for m in msgs] == ["document", "image"]
    assert [m.text for m in msgs] == ["two files", None]
    assert [m.media_id for m in msgs] == ["u0", "u1"]


def test_phone_normalisation_with_sender_map(audit_db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "wa_test_sender_map", "919123456789=SRR")
    [m] = TwilioWhatsAppChannel().parse_inbound({**BASE, "From": "whatsapp:+919123456789", "Body": "hi"})
    assert m.from_phone == "919123456789"
    with SessionLocal() as s:
        assert transporter_for_phone(s, m.from_phone).code == "SRR"


# ---- signature ----
@pytest.fixture
def received(monkeypatch):
    got = []

    async def fake(msg, channel, *a, **k):
        got.append((msg, channel))

    monkeypatch.setattr(router_mod, "receive_inbound", fake)
    return got


def post(client, path, form, url=HOOK, sign=True, sig=None):
    headers = {}
    if sign:
        headers["X-Twilio-Signature"] = sig or router_mod.signature_for(url, form, TOKEN)
    return client.post(path, data=form, headers=headers)


def test_signature_matches_documented_algorithm():
    import base64
    import hashlib
    import hmac
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    params = {"To": "+18005551212", "Digits": "1234", "From": "+14158675309"}
    data = url + "Digits1234From+14158675309To+18005551212"  # url + sorted key+value pairs
    expected = base64.b64encode(hmac.new(b"12345", data.encode(), hashlib.sha1).digest()).decode()
    assert router_mod.signature_for(url, params, "12345") == expected


def test_inbound_valid_signature_returns_twiml(audit_db, cfg, received):  # noqa: F811
    form = {**BASE, "Body": "hello", "NumMedia": "0"}
    r = post(TestClient(app), "/webhooks/twilio", form)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/xml")
    assert "<Response/>" in r.text
    assert [m.wa_message_id for m, _ in received] == ["SM1"]
    assert received[0][1].name == "twilio"


def test_inbound_invalid_signature_403(audit_db, cfg, received):  # noqa: F811
    form = {**BASE, "Body": "hello"}
    assert post(TestClient(app), "/webhooks/twilio", form, sig="bad").status_code == 403
    assert post(TestClient(app), "/webhooks/twilio", form, sign=False).status_code == 403
    assert received == []


def test_forwarded_headers_used_when_no_configured_url(audit_db, cfg, received, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "twilio_webhook_url", "")
    form = {**BASE, "Body": "x"}
    sig = router_mod.signature_for("https://abc.ngrok.app/webhooks/twilio", form, TOKEN)
    r = TestClient(app).post("/webhooks/twilio", data=form, headers={
        "X-Twilio-Signature": sig, "X-Forwarded-Proto": "https", "X-Forwarded-Host": "abc.ngrok.app"})
    assert r.status_code == 200


# ---- send_text ----
class Capture:
    def __init__(self):
        self.calls = []

    def __call__(self, url, **kw):
        self.calls.append((url, kw))
        return httpx.Response(201, json={"sid": f"SMout{len(self.calls)}"}, request=httpx.Request("POST", url))


def test_send_text_posts_form_and_returns_sid(cfg, monkeypatch):
    cap = Capture()
    monkeypatch.setattr(twilio_mod.httpx, "post", cap)
    sid = TwilioWhatsAppChannel().send_text("+91 98000-01204", "Namaste", "hi")
    assert sid == "SMout1"
    url, kw = cap.calls[0]
    assert url == "https://api.twilio.com/2010-04-01/Accounts/ACtest/Messages.json"
    assert kw["auth"] == ("ACtest", TOKEN)
    assert kw["data"] == {"From": "whatsapp:+14155238886", "To": "whatsapp:+919800001204", "Body": "Namaste",
                          "StatusCallback": "https://demo.ngrok.app/webhooks/twilio/status"}


def test_send_text_splits_long_body(cfg, monkeypatch):
    cap = Capture()
    monkeypatch.setattr(twilio_mod.httpx, "post", cap)
    body = " ".join(["word"] * 900)  # 4499 chars
    assert TwilioWhatsAppChannel().send_text("919800001204", body) == "SMout1"
    parts = [kw["data"]["Body"] for _, kw in cap.calls]
    assert len(parts) >= 3 and all(len(p) <= 1600 for p in parts)
    assert " ".join(parts).split() == body.split()


def test_download_media_uses_basic_auth_and_redirects(cfg, monkeypatch):
    seen = {}

    def fake_get(url, **kw):
        seen.update(url=url, **kw)
        return httpx.Response(200, content=b"PDF", headers={"content-type": "application/pdf"},
                              request=httpx.Request("GET", url))

    monkeypatch.setattr(twilio_mod.httpx, "get", fake_get)
    assert TwilioWhatsAppChannel().download_media("https://api.twilio.com/m/1") == (b"PDF", "application/pdf")
    assert seen["auth"] == ("ACtest", TOKEN) and seen["follow_redirects"] is True


# ---- status callback ----
@pytest.fixture
def sent(audit_db, cfg):  # noqa: F811
    with SessionLocal() as s:
        s.add(Message(id="t1", direction=Direction.OUT, channel="twilio", phone="919800001204",
                      body="hi", status="sent", wa_message_id="SMout1"))
        s.commit()
    return TestClient(app)


def row():
    with SessionLocal() as s:
        return s.get(Message, "t1")


def test_undelivered_marks_delivery_failed(sent):
    form = {"MessageSid": "SMout1", "MessageStatus": "undelivered", "ErrorCode": "63016",
            "ErrorMessage": "Outside the 24h window"}
    assert post(sent, "/webhooks/twilio/status", form, url=HOOK + "/status").status_code == 200
    m = row()
    assert m.status == "delivery_failed"
    assert m.delivery_error["code"] == 63016 and "24h" in m.delivery_error["message"]


def test_delivered_and_read_set_timestamps(sent):
    url = HOOK + "/status"
    post(sent, "/webhooks/twilio/status", {"MessageSid": "SMout1", "MessageStatus": "delivered"}, url=url)
    assert row().delivered_at is not None
    post(sent, "/webhooks/twilio/status", {"MessageSid": "SMout1", "MessageStatus": "read"}, url=url)
    assert row().read_at is not None


def test_status_bad_signature_403(sent):
    r = post(sent, "/webhooks/twilio/status", {"MessageSid": "SMout1", "MessageStatus": "failed"}, sig="bad")
    assert r.status_code == 403 and row().status == "sent"


# ---- dispatch ----
def test_get_channel_names():
    assert isinstance(get_channel("twilio"), TwilioWhatsAppChannel)
    assert isinstance(get_channel("whatsapp"), WhatsAppCloudChannel)
    assert isinstance(get_channel("simulator"), SimulatorChannel)


def test_dispatch_uses_twilio_channel(audit_db, cfg, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(TwilioWhatsAppChannel, "send_text",
                        lambda self, to, body, lang="en", *, message_id=None: calls.append(to) or "SMx")
    with SessionLocal() as s:
        s.add(Message(id="d1", direction=Direction.OUT, channel="twilio", phone="919800001204",
                      body="hi", status="draft"))
        s.commit()
    assert act.dispatch(["d1"]) == ["d1"] and calls == ["919800001204"]
    with SessionLocal() as s:
        m = s.get(Message, "d1")
        assert m.status == "sent" and m.wa_message_id == "SMx"
