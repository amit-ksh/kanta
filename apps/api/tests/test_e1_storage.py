"""Task E1: file storage backends (disk and Postgres), deploy-oriented config."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import storage
from app.config import Settings, settings
from app.db import SessionLocal
from app.main import app, create_app
from app.models import Evidence, StoredFile
from app.public_link import make_token
from tests.test_a4_backend import post_burst, wait_idle
from tests.test_audit_pipeline import audit_db  # noqa: F401  (fixture)


@pytest.mark.parametrize("backend", ["disk", "db"])
def test_put_get_round_trip(audit_db, monkeypatch, backend):  # noqa: F811
    monkeypatch.setattr(settings, "storage_backend", backend)
    data = "रसीद LR 458821".encode()
    with SessionLocal() as session:
        uri = storage.put(data, "text/plain; charset=utf-8", "dir" + chr(92) + "sub/रसीद:1.txt", scope="b1",
                          session=session)
        session.commit()
    assert storage.is_db(uri) == (backend == "db")
    assert storage.get(uri) == (data, "text/plain")
    assert storage.read_text(uri) == data.decode()
    assert storage.display_name(uri) == "रसीद_1.txt"
    with SessionLocal() as session:
        rows = session.scalars(select(StoredFile)).all()
    if backend == "db":
        assert len(rows) == 1 and rows[0].size == len(data) and rows[0].data == data
    else:
        assert rows == []
    with pytest.raises(storage.StorageError):
        storage.get("db://missing/x_y.txt" if backend == "db" else str(settings.upload_path / "nope"))


def test_disk_rows_stay_readable_under_db_backend(audit_db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "storage_backend", "disk")
    old = storage.put(b"old file", "text/plain", "old.txt", scope="b1")
    monkeypatch.setattr(settings, "storage_backend", "db")
    assert storage.read_bytes(old) == b"old file"
    with pytest.raises(storage.StorageError):
        storage.get(str(settings.upload_path.parent / "elsewhere.txt"), confine=True)


def test_db_backend_evidence_download_and_public_upload(audit_db, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "storage_backend", "db")
    monkeypatch.setattr(settings, "inbound_quiet_seconds", 0.05)
    with TestClient(app) as client:
        first, _ = post_burst(client, tmp_path)
        wait_idle()
        with SessionLocal() as session:
            rows = session.scalars(select(Evidence)).all()
            assert rows and all(storage.is_db(row.file_uri) for row in rows)
            excel = next(row for row in rows if row.file_uri.endswith("_bill.xlsx"))
            excel_id, excel_bytes = excel.id, storage.read_bytes(excel.file_uri)
        assert not settings.upload_path.exists() or not any(settings.upload_path.rglob("*.xlsx"))
        response = client.get(f"/api/files/{excel_id}")
        assert response.status_code == 200 and response.content == excel_bytes
        assert response.headers["content-disposition"].startswith("attachment")
        assert "bill.xlsx" in response.headers["content-disposition"]
        assert response.headers["x-content-type-options"] == "nosniff"
        assert client.get("/api/files/nope").status_code == 404
        detail = client.get(f"/api/bills/{first['bill_id']}").json()
        assert any(doc["url"] == f"/api/files/{excel_id}" for doc in detail["documents"])
        # The audit parsed the stored workbook (no local file existed for it).
        assert detail["lines"]

        token = make_token(first["bill_id"])
        slip = b"LR No: 458821\nTruck: MH12AB1234"
        response = client.post(f"/api/public/bills/{token}/files",
                               files={"file": ("slip.txt", slip, "text/plain")})
        assert response.status_code == 200
        wait_idle()
        with SessionLocal() as session:
            slips = [row for row in session.scalars(select(Evidence))
                     if row.file_uri.endswith("_slip.txt")]
            assert len(slips) == 1 and storage.is_db(slips[0].file_uri)
            assert storage.read_bytes(slips[0].file_uri) == slip
            assert session.get(StoredFile, storage._db_id(slips[0].file_uri)).sha256 == slips[0].sha256
        served = client.get(f"/api/files/{slips[0].id}")
        assert served.content == slip and served.headers["content-type"].startswith("text/plain")


def test_database_url_is_normalised_for_psycopg():
    def url(value):
        return Settings(_env_file=None, database_url=value).database_url

    expected = "postgresql+psycopg://u:p@ep-x.neon.tech/db?sslmode=require"
    assert url("postgres://u:p@ep-x.neon.tech/db?sslmode=require") == expected
    assert url("postgresql://u:p@ep-x.neon.tech/db?sslmode=require") == expected
    assert url(expected) == expected
    assert url("sqlite:///x.db") == "sqlite:///x.db"


def test_cors_origins_include_public_url_and_optional_list(monkeypatch):
    monkeypatch.setattr(settings, "public_web_url", "https://kanta-web.me.workers.dev/")
    monkeypatch.setattr(settings, "cors_origins", "https://a.example, https://b.example/ ,")
    assert settings.cors_origin_list == [
        "http://localhost:3000", "https://kanta-web.me.workers.dev",
        "https://a.example", "https://b.example",
    ]
    client = TestClient(create_app())
    for origin in ("https://b.example", "https://kanta-web.me.workers.dev"):
        response = client.options("/api/bills", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET"})
        assert response.headers["access-control-allow-origin"] == origin
    denied = client.options("/api/bills", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in denied.headers
