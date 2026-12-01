from fastapi.testclient import TestClient

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Bill
from app.public_link import make_token
from app.sie.client import DECIDE_MODEL
from tests.test_audit_pipeline import audit_db  # noqa: F401


def test_meta_models_follow_audit_configuration(monkeypatch):
    monkeypatch.setattr(settings, "sie_extract_llm_model", "extract-primary")
    monkeypatch.setattr(settings, "sie_extract_model", "extract-fallback")
    monkeypatch.setattr(settings, "sie_translate_model", "unused-translate")
    monkeypatch.setattr(settings, "llm_reply_model", "anthropic:reply-primary")
    monkeypatch.setattr(settings, "llm_fallback_model", "openai_compat:reply-fallback")
    monkeypatch.setattr(settings, "sie_guard_model", "llm")
    monkeypatch.setattr(settings, "sie_chat_model", "chat-guard")
    monkeypatch.setattr(settings, "match_rerank", False)
    monkeypatch.setattr(settings, "decide_engine", "gliner-decide")
    client = TestClient(app)
    response = client.get("/api/meta/models")
    assert response.status_code == 200
    data = response.json()
    assert all(set(row) == {"capability", "model", "role", "used"} for row in data)
    models = [(row["capability"], row["model"], row["role"], row["used"]) for row in data]
    assert [row[1:] for row in models if row[0] == "extract"] == [
        ("extract-primary", "primary", True), ("reply-fallback", "fallback", True),
        ("extract-fallback", "fallback", True),
    ]
    assert ("reply", "reply-primary", "primary", True) in models
    assert ("reply", "reply-fallback", "fallback", True) in models
    assert ("decide", DECIDE_MODEL, "primary", True) in models
    assert ("guard", "chat-guard", "primary", True) in models
    assert ("translate", "unused-translate", "primary", False) in models
    assert ("rerank", settings.sie_rerank_model, "primary", False) in models

    monkeypatch.setattr(settings, "decide_engine", "llm")
    monkeypatch.setattr(settings, "llm_decide_model", "sie:decision-primary")
    assert [row["model"] for row in client.get("/api/meta/models").json()
            if row["capability"] == "decide"] == ["decision-primary", "reply-fallback"]
    monkeypatch.setattr(settings, "decide_engine", "rules")
    assert all(row["capability"] != "decide" for row in client.get("/api/meta/models").json())


def test_public_bill_keeps_legacy_reason_and_fills_missing_language(audit_db):  # noqa: F811
    with SessionLocal() as session:
        bill = Bill(audit_result={
            "reply_lang": "en",
            "lines": [{
                "line_no": 1, "charge_type": "toll", "billed_amount": "500.00", "verdict": "HOLD",
                "transporter_reason": "Waiting for the original toll receipt.",
            }],
        })
        session.add(bill)
        session.commit()
        token = make_token(bill.id)

    response = TestClient(app).get(f"/api/public/bills/{token}")
    assert response.status_code == 200
    line, = response.json()["lines"]
    assert line["reason"] == line["reason_en"] == "Waiting for the original toll receipt."
    assert line["reason_hi"] == "इस मद की राशि रोक पर है।"


def test_titles_are_code_built_and_leak_nothing(audit_db):  # noqa: F811
    description = "Detention | LR No: 458821 | Truck: MH12AB1234 | INR 6,000.00"
    with SessionLocal() as session:
        bill = Bill(audit_result={"lines": [
            {
                "line_no": 1, "charge_type": "detention", "description": description,
                "lr_no": "458821", "matched_shipment_lr": "458821",
                "matched_rate_line_code": "RATE-PNQ-NSK-32FT", "match_score": 1,
                "billed_amount": "6000.00", "verdict": "HOLD",
            },
            {"line_no": 2, "charge_type": "toll", "billed_amount": "500.00", "verdict": "ASK"},
            {
                "line_no": 3, "charge_type": "freight", "lr_no": "458822",
                "billed_amount": "18400.00", "verdict": "APPROVE",
            },
        ]})
        session.add(bill)
        session.commit()
        bill_id, token = bill.id, make_token(bill.id)

    client = TestClient(app)
    response = client.get(f"/api/public/bills/{token}")
    assert response.status_code == 200
    detention, toll, freight = response.json()["lines"]
    assert detention["description"] == description
    assert detention["lr_no"] == "458821"
    assert detention["title_en"] == "Detention · LR 458821"
    assert detention["title_hi"] == "रुकने का शुल्क (डिटेंशन) · LR 458821"
    assert {"matched_shipment_lr", "matched_rate_line_code", "match_score"}.isdisjoint(detention)
    assert "RATE-" not in detention["title_en"] + detention["title_hi"]
    assert toll["lr_no"] is None
    assert (toll["title_en"], toll["title_hi"]) == ("Toll", "टोल")
    assert freight["title_hi"] == "माल भाड़ा · LR 458822"

    detail = client.get(f"/api/bills/{bill_id}")
    assert detail.status_code == 200
    assert [(line["title_en"], line["title_hi"]) for line in detail.json()["lines"]] == [
        ("Detention · LR 458821", "रुकने का शुल्क (डिटेंशन) · LR 458821"),
        ("Toll", "टोल"),
        ("Freight · LR 458822", "माल भाड़ा · LR 458822"),
    ]
