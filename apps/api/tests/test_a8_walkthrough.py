import csv
from datetime import UTC, date, datetime
from decimal import Decimal
from io import StringIO

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus
from app.main import app, create_app
from app.models import Approval, Bill, BillLine, Transporter
from tests.test_audit_pipeline import audit_db  # noqa: F401  (fixture)


def test_configured_public_origin_can_call_api(monkeypatch):
    monkeypatch.setattr(settings, "public_web_url", "http://localhost:3016/")
    client = TestClient(create_app())
    response = client.options("/api/bills", headers={
        "Origin": "http://localhost:3016",
        "Access-Control-Request-Method": "POST",
    })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3016"


def test_export_only_approved_bills_and_redownload_original_csv(audit_db):  # noqa: F811
    decided_at = datetime(2026, 11, 28, 15, 14, tzinfo=UTC)
    with SessionLocal() as session:
        transporter = session.scalar(select(Transporter))
        transporter.gstin = "27ABCDE1234F1Z5"
        approved = Bill(
            bill_no="SRR/2611/0457", transporter_id=transporter.id,
            status=BillStatus.APPROVED, bill_date=date(2026, 11, 26),
            audit_result={"total_billed": "99", "total_payable": "99"},
        )
        untouched = {status: Bill(status=status) for status in BillStatus if status != BillStatus.APPROVED}
        session.add_all([approved, *untouched.values()])
        session.flush()
        approved_id = approved.id
        session.add_all([
            BillLine(bill_id=approved_id, line_no=1, charge_type="freight",
                     billed_amount=Decimal("1000.15"), payable_amount=Decimal("1000.15")),
            BillLine(bill_id=approved_id, line_no=2, charge_type="toll",
                     billed_amount=Decimal("200.05"), payable_amount=Decimal("100.10")),
            Approval(bill_id=approved_id, amount=Decimal("1100.25"), approver="Asha", decided_at=decided_at),
            Approval(bill_id=untouched[BillStatus.PAID_EXPORTED].id,
                     amount=Decimal("200.05"), approver="Asha", decided_at=decided_at),
        ])
        session.commit()
        ids = {status: bill.id for status, bill in untouched.items()}

    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "text/csv" in schema["paths"]["/api/bills/export"]["post"]["responses"]["200"]["content"]
        assert client.post("/api/bills/export", json={"approver": " "}).status_code == 422
        response = client.post("/api/bills/export", json={"approver": " Priya "})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        row, = csv.DictReader(StringIO(response.text))
        assert row == {
            "bill_no": "SRR/2611/0457", "transporter": "Shree Ram Roadlines",
            "gstin": "27ABCDE1234F1Z5", "bill_date": "2026-11-26",
            "total_billed": "1200.20", "total_payable": "1100.25",
            "approved_by": "Asha", "approved_at": decided_at.replace(tzinfo=None).isoformat(), "line_count": "2",
        }
        batch, = client.get("/api/exports").json()
        assert set(batch) == {"id", "at", "by", "bill_ids"}
        assert batch["at"] and batch["by"] == "Priya" and batch["bill_ids"] == [approved_id]
        assert response.headers["content-disposition"] == f'attachment; filename="payments-{batch["id"]}.csv"'
        assert client.post("/api/bills/export", json={"approver": "Priya"}).status_code == 409
        assert client.get("/api/exports").json() == [batch]
        assert client.get("/api/exports/missing.csv").status_code == 404

        with SessionLocal() as session:
            bill = session.get(Bill, approved_id)
            assert bill.status == BillStatus.PAID_EXPORTED
            assert all(session.get(Bill, id_).status == status for status, id_ in ids.items())
            session.get(Transporter, bill.transporter_id).name = "Renamed Transporter"
            session.commit()
        redownload = client.get(f'/api/exports/{batch["id"]}.csv')
        assert redownload.content == response.content
        assert redownload.headers["content-disposition"] == response.headers["content-disposition"]
