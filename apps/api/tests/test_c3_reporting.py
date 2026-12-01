"""Read-only reporting endpoints against the persisted bill, rule, and message tables."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.enums import BillStatus, Direction, Verdict
from app.main import app
from app.models import (
    Bill,
    BillLine,
    LineOverride,
    Match,
    Message,
    RateContract,
    RateLine,
    RunStep,
    Transporter,
)
from app.routers.reporting import INDIA
from tests.test_audit_pipeline import audit_db  # noqa: F401


@pytest.fixture
def reporting_data(audit_db):  # noqa: F811
    now = datetime.now(INDIA).replace(hour=12, minute=0, second=0, microsecond=0).astimezone(UTC)
    with SessionLocal() as session:
        carrier = session.scalar(select(Transporter))
        contract = session.scalar(select(RateContract))
        contract.valid_to = now + timedelta(days=30)
        rate = session.scalar(select(RateLine))
        other = Transporter(name="Unbilled Transporter")
        latest = Bill(
            bill_no="C3-LATEST", transporter_id=carrier.id, created_at=now,
            status=BillStatus.PENDING_APPROVAL, run_id="c3-latest",
            audit_result={"lines": [
                {"line_no": 1, "matched_rate_line_code": rate.code},
                {"line_no": 2, "matched_rate_line_code": rate.code},
            ]},
        )
        waiting = Bill(
            bill_no="C3-WAITING", transporter_id=carrier.id, created_at=now - timedelta(days=1),
            status=BillStatus.WAITING_ON_TRANSPORTER, run_id="c3-waiting",
        )
        old = Bill(
            bill_no="C3-OLD", transporter_id=carrier.id, created_at=now - timedelta(days=50),
            status=BillStatus.APPROVED, run_id="c3-offline",
        )
        draft = Bill(bill_no="C3-DRAFT", created_at=now)
        session.add_all([other, latest, waiting, old, draft])
        session.flush()

        def line(bill, num, billed, payable, verdict, rules=()):
            return BillLine(
                bill_id=bill.id, line_no=num, charge_type="freight", billed_amount=Decimal(billed),
                payable_amount=None if payable is None else Decimal(payable), verdict=verdict, rule_ids=list(rules),
            )

        duplicate = line(waiting, 3, "20.00", "0.00", Verdict.DISPUTE, ["R-DUP-02"])
        session.add_all([
            line(latest, 1, "100.12", "80.10", Verdict.REDUCE, ["R-RATE-01", "R-VEH-01"]),
            line(latest, 2, "50.03", "50.03", Verdict.APPROVE),
            line(waiting, 1, "90.00", None, Verdict.ASK, ["R-RATE-01"]),
            line(waiting, 2, "10.35", "0.00", Verdict.HOLD, ["R-DET-01"]),
            duplicate,
            line(old, 1, "300.00", "300.00", Verdict.APPROVE),
            line(draft, 1, "999.00", None, None),
        ])
        session.flush()
        session.add(Match(bill_line_id=duplicate.id, chosen_id=rate.id))
        question_at = waiting.created_at
        session.add_all([
            Message(bill_id=waiting.id, direction=Direction.OUT, channel="simulator",
                    kind="question", status="sent", seq=100, created_at=question_at),
            Message(bill_id=waiting.id, direction=Direction.IN, channel="simulator",
                    status="processed", seq=101, created_at=question_at + timedelta(hours=2)),
            Message(bill_id=latest.id, direction=Direction.OUT, channel="simulator",
                    status="needs_review", seq=102, created_at=now),
            RunStep(run_id=latest.run_id, step="EXTRACT", status="ok", latency_ms=1000,
                    output={"calls": [{"engine": "llm:sie:extract"}, {"engine": "llm:openai_compat:model"}],
                            "model_calls": [{"engine": "llm:sie:extract"}]}),
            RunStep(run_id=latest.run_id, step="ACT", status="ok", latency_ms=3000),
            RunStep(run_id=waiting.run_id, step="MATCH", status="ok", latency_ms=2000,
                    output={"model_calls": [{"engine": "sie:rerank"}]}),
            RunStep(run_id=old.run_id, step="DECIDE", status="ok", latency_ms=10,
                    output={"calls": [{"engine": "llm:openai_compat:model"}]}),
        ])
        session.commit()
        return carrier.id, other.id, latest.id, waiting.id, rate.code


def test_dashboard_reconciles_decimal_sums_and_attention(reporting_data):
    carrier, _, latest, waiting, _ = reporting_data
    client = TestClient(app)
    response = client.get("/api/dashboard")
    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["period_days"], data["bills_audited"], data["lines_audited"]) == (30, 2, 5)
    assert (data["total_billed"], data["total_payable"], data["savings"]) == ("270.50", "130.13", "40.02")
    assert (data["held"], data["awaiting_info"]) == ("10.35", "90.00")
    assert {row["rule_id"]: row["amount"] for row in data["savings_by_rule"]} == {
        "R-RATE-01": "20.02", "R-DUP-02": "20.00",
    }
    assert sum(Decimal(row["savings"]) for row in data["daily"]) == Decimal(data["savings"])
    assert sum(row["bills"] for row in data["daily"]) == 2
    assert data["verdict_counts"] == {"APPROVE": 1, "REDUCE": 1, "DISPUTE": 1, "HOLD": 1, "ASK": 1}
    assert data["by_transporter"][0]["transporter_id"] == carrier
    assert data["by_transporter"][0]["dispute_rate"] == 0.2
    assert (data["by_transporter"][0]["held"], data["by_transporter"][0]["awaiting_info"]) == ("10.35", "90.00")
    assert data["auto_decided_share"] == 0.8
    assert (data["median_audit_seconds"], data["sie_calls"], data["online_runs"]) == (3, 2, 2)
    assert set(data["open"].values()) == {1}
    assert {(row["kind"], row["id"]) for row in data["attention"]} == {
        ("ask", waiting), ("hold", waiting), ("dispute", waiting),
        ("needs_review_messages", latest), ("pending_approval", latest),
    }
    mixed = client.get("/api/dashboard", params={"days": 90}).json()
    assert mixed["bills_audited"] == 3
    assert (mixed["median_audit_seconds"], mixed["sie_calls"], mixed["online_runs"]) == (3, 2, 2)
    assert client.get("/api/dashboard", params={"days": 0}).status_code == 422


def test_contract_terms_and_audit_usage(reporting_data):
    carrier, _, latest, waiting, code = reporting_data
    response = TestClient(app).get("/api/contracts")
    assert response.status_code == 200, response.text
    contract, = response.json()
    assert contract["transporter_id"] == carrier
    rate, = contract["rate_lines"]
    assert (rate["code"], rate["base_rate"], rate["free_hours"], rate["lines_billed"]) == (code, "18400.00", 24, 3)
    assert rate["transporter"] == contract["transporter"]
    assert rate["valid_to"] and rate["aliases"] == ["Pune-Nsk", "PNQ-NSK"]
    assert [row["id"] for row in rate["recent_audits"]] == [latest, waiting]
    assert rate["last_billed_at"] == rate["recent_audits"][0]["created_at"]


def test_transporter_totals_and_recent_bills(reporting_data):
    carrier, other, latest, waiting, code = reporting_data
    client = TestClient(app)
    response = client.get("/api/transporters")
    assert response.status_code == 200, response.text
    rows = {row["id"]: row for row in response.json()}
    assert (rows[carrier]["bills"], rows[carrier]["open_issues"], rows[carrier]["savings"]) == (3, 2, "40.02")
    assert (rows[carrier]["held"], rows[carrier]["awaiting_info"]) == ("10.35", "90.00")
    assert rows[other]["bills"] == 0 and Decimal(rows[other]["savings"]) == 0

    detail = client.get(f"/api/transporters/{carrier}").json()
    assert (detail["billed"], detail["payable"], detail["savings"]) == ("570.50", "430.13", "40.02")
    assert (detail["held"], detail["awaiting_info"]) == ("10.35", "90.00")
    assert detail["avg_reply_hours"] == 2
    assert [row["id"] for row in detail["recent_bills"][:2]] == [latest, waiting]
    assert sum(Decimal(row["billed"]) for row in detail["recent_bills"]) == Decimal(detail["billed"])
    assert detail["rate_lines"][0]["code"] == code
    assert client.get("/api/transporters/unknown").status_code == 404


def test_dashboard_excludes_a_manual_override_from_automatic_decisions(reporting_data):
    _, _, latest, _, _ = reporting_data
    with SessionLocal() as session:
        line = session.scalar(select(BillLine).where(BillLine.bill_id == latest, BillLine.line_no == 1))
        line.payable_amount = Decimal("75.00")
        session.add(LineOverride(bill_line_id=line.id, before={}, after={}, note="Controller verified"))
        session.commit()
    response = TestClient(app).get("/api/dashboard")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["auto_decided_share"] == 0.6
    assert data["savings"] == "45.12"
    assert data["savings_by_rule"][0]["rule_id"] == "MANUAL_OVERRIDE"
    assert data["savings_by_rule"][0]["amount"] == "25.12"


def test_dashboard_metrics_are_null_without_sie_calls(reporting_data):
    with SessionLocal() as session:
        for step in session.scalars(select(RunStep)):
            step.output = {"calls": [{"engine": "llm:openai_compat:model"}]}
        session.commit()
    response = TestClient(app).get("/api/dashboard")
    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["median_audit_seconds"], data["sie_calls"], data["online_runs"]) == (None, None, 0)
