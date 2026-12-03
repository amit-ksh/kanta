import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import auth
from app.config import settings
from app.db import SessionLocal
from app.main import app, create_app
from app.models import Approval, ExportBatch
from tests.test_a4_backend import post_burst, wait_idle
from tests.test_audit_pipeline import audit_db  # noqa: F401  (fixture)

PASSWORD = "correct horse battery"


@pytest.fixture
def enabled(monkeypatch):
    entry = f"asha:{auth.hash_password(PASSWORD, n=2**10)}:Asha Verma"
    other = f"ravi:{auth.hash_password('another password', n=2**10)}:Ravi"
    monkeypatch.setattr(settings, "auth_users", f"{entry};{other}")
    monkeypatch.setattr(settings, "auth_secret", "test-secret-test-secret")
    return TestClient(app)


def login(client, username="asha", password=PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def bearer(client):
    return {"Authorization": f"Bearer {login(client).json()['token']}"}


def test_login_ok(enabled):
    r = login(enabled)
    assert r.status_code == 200
    body = r.json()
    assert body["user"] == {"username": "asha", "display_name": "Asha Verma"}
    assert body["expires_at"] > time.time() + 11 * 3600
    me = enabled.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.json()["display_name"] == "Asha Verma"
    assert enabled.post("/api/auth/logout", headers={"Authorization": f"Bearer {body['token']}"}).status_code == 204


def test_bad_password_and_unknown_user_share_one_message(enabled):
    a, b = login(enabled, password="nope nope nope"), login(enabled, username="ghost")
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"] == "Invalid username or password"


def test_requires_token(enabled, audit_db):  # noqa: F811
    for path in ("/api/bills", "/api/dashboard", "/api/transporters", "/api/contracts",
                 "/api/exports", "/api/auth/me"):
        assert enabled.get(path).status_code == 401, path
    assert enabled.get("/api/bills").status_code == 401
    assert enabled.post("/api/bills/x/approve", json={"approver": "x"}).status_code == 401
    assert enabled.get("/api/bills", headers={"Authorization": "Basic abc"}).status_code == 401
    assert enabled.get("/api/bills", headers=bearer(enabled)).status_code == 200


def test_expired_and_tampered_tokens(enabled, monkeypatch):
    user = auth.User("asha", "Asha Verma")
    expired, _ = auth.create_token(user, now=time.time() - 13 * 3600)
    assert enabled.get("/api/bills", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    token = login(enabled).json()["token"]
    body, sig = token.split(".")
    for bad in (f"{body}.{sig[:-2]}AA", f"{body[:-2]}AA.{sig}", "garbage", f"{body}."):
        assert enabled.get("/api/bills", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
    # Bumping the token version, or removing the user, invalidates old tokens.
    monkeypatch.setattr(settings, "auth_token_version", 2)
    assert enabled.get("/api/bills", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    monkeypatch.setattr(settings, "auth_token_version", 1)
    monkeypatch.setattr(settings, "auth_users", settings.auth_users.split(";")[1])
    assert enabled.get("/api/bills", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_public_allow_list_stays_reachable(enabled):
    assert enabled.get("/health").status_code == 200
    assert enabled.get("/api/meta/models").status_code == 200
    assert enabled.get("/api/public/bills/not-a-token").status_code != 401
    assert enabled.post("/api/public/bills/not-a-token/files").status_code != 401
    assert enabled.get("/webhooks/whatsapp").status_code != 401
    assert enabled.post("/webhooks/twilio").status_code != 401
    assert login(enabled).status_code == 200


def test_rate_limit(enabled):
    for _ in range(auth.LOGIN_LIMIT):
        assert login(enabled, password="wrong wrong").status_code == 401
    assert login(enabled, password="wrong wrong").status_code == 429
    assert login(enabled).status_code == 429  # even the right password, while blocked
    auth.limiter.reset()
    assert login(enabled).status_code == 200


def test_rate_limit_is_per_username(enabled):
    for i in range(auth.LOGIN_LIMIT):
        enabled.post("/api/auth/login", json={"username": "asha", "password": "x"},
                     headers={"X-Forwarded-For": f"10.0.0.{i}"})
    r = enabled.post("/api/auth/login", json={"username": "asha", "password": PASSWORD},
                     headers={"X-Forwarded-For": "10.9.9.9"})
    assert r.status_code == 429
    assert enabled.post("/api/auth/login", json={"username": "ravi", "password": "another password"},
                        headers={"X-Forwarded-For": "10.9.9.9"}).status_code == 200


def test_auth_disabled_when_no_users(audit_db):  # noqa: F811
    client = TestClient(app)
    assert settings.auth_users == ""
    assert client.get("/api/bills").status_code == 200
    assert client.get("/api/dashboard").status_code == 200
    assert client.post("/api/auth/login", json={"username": "a", "password": "b"}).status_code == 404


def test_refuses_to_start_without_secret(monkeypatch):
    monkeypatch.setattr(settings, "auth_users", f"a:{auth.hash_password('x', n=2**10)}:A")
    monkeypatch.setattr(settings, "auth_secret", "")
    with pytest.raises(RuntimeError, match="AUTH_SECRET"):
        create_app()
    monkeypatch.setattr(settings, "auth_users", "broken-entry")
    monkeypatch.setattr(settings, "auth_secret", "s")
    with pytest.raises(RuntimeError):
        create_app()


def test_password_hash_roundtrip():
    stored = auth.hash_password("hunter2hunter2", n=2**10)
    assert stored.startswith("scrypt$1024$8$1$")
    assert auth.verify_password("hunter2hunter2", stored)
    assert not auth.verify_password("hunter3", stored)
    assert not auth.verify_password("x", "plaintext") and not auth.verify_password("x", "scrypt$3$8$1$a$b")


def test_actions_record_session_user(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first, _ = post_burst(client, tmp_path)
        wait_idle()
        url = f"/api/bills/{first['bill_id']}"
        entry = f"asha:{auth.hash_password(PASSWORD, n=2**10)}:Asha Verma"
        monkeypatch.setattr(settings, "auth_users", entry)
        monkeypatch.setattr(settings, "auth_secret", "test-secret-test-secret")
        headers = bearer(client)
        assert client.patch(f"{url}/lines/1", headers=headers, json={
            "verdict": "REDUCE", "payable_amount": "1500.00", "note": "Checked.", "by": "Forged"}).status_code == 200
        assert client.post(f"{url}/submit-approval", headers=headers).status_code == 200
        # No approver field needed with a session; a forged one is ignored.
        approved = client.post(f"{url}/approve", headers=headers, json={"approver": "Somebody Else"})
        assert approved.status_code == 200
        assert approved.json()["overrides"][0]["by"] == "Asha Verma"
        export = client.post("/api/bills/export", headers=headers, json={})
        assert export.status_code == 200 and "Asha Verma" in export.text
        with SessionLocal() as session:
            assert [a.approver for a in session.scalars(select(Approval))] == ["Asha Verma"]
            assert [b.by for b in session.scalars(select(ExportBatch))] == ["Asha Verma"]


def test_actor_name_fallbacks():
    class Req:
        class state:
            user = None

    assert auth.actor_name(Req, "  Sam ") == "Sam"
    assert auth.actor_name(Req, None, "Controller") == "Controller"
    with pytest.raises(HTTPException):
        auth.actor_name(Req, None)
    Req.state.user = auth.User("asha", "Asha Verma")
    assert auth.actor_name(Req, "Sam") == "Asha Verma"
