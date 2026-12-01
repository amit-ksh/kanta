from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

from app.rules import r_det_01, r_drp_01, r_dup_02, r_rate_01, r_veh_01

T0 = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)


def test_rate_ok_and_over():
    ok = r_rate_01(D("18000"), D("18000"))
    assert ok.passed and ok.payable_amount == D("18000.00") and ok.delta == 0
    under = r_rate_01(D("17000"), D("18000"))
    assert under.passed and under.payable_amount == D("17000.00")
    over = r_rate_01(D("19500.50"), D("18000"))
    assert not over.passed and over.payable_amount == D("18000.00")
    assert over.delta == D("1500.50") and over.rule_id == "R-RATE-01"


def test_detention_within_free():
    r = r_det_01(D("3000"), T0, T0 + timedelta(hours=24), 24, D("3000"))
    assert not r.passed and r.payable_amount == D("0.00") and r.delta == D("3000.00")
    assert r.facts["billable_days"] == 0


def test_detention_one_started_day():
    r = r_det_01(D("3000"), T0, T0 + timedelta(hours=30), 24, D("3000"))
    assert r.passed and r.payable_amount == D("3000.00") and r.facts["billable_days"] == 1


def test_detention_two_days_exact_boundary():
    r = r_det_01(D("6000"), T0, T0 + timedelta(hours=72), 24, D("3000"))
    assert r.facts["billable_days"] == 2 and r.passed
    r2 = r_det_01(D("9000"), T0, T0 + timedelta(hours=73), 24, D("3000"))
    assert r2.facts["billable_days"] == 3 and r2.passed


def test_detention_overbilled_reduced():
    r = r_det_01(D("9000"), T0, T0 + timedelta(hours=40), 24, D("3000"))
    assert not r.passed and r.payable_amount == D("3000.00") and r.delta == D("6000.00")


def test_detention_missing_timestamps():
    r = r_det_01(D("3000"), None, T0, 24, D("3000"))
    assert not r.passed and r.payable_amount == D("0.00") and r.facts["needs_evidence"]


def test_duplicate_lr():
    d = r_dup_02("LR1", {"LR1"}, billed_amount=D("100"))
    assert not d.passed and d.payable_amount == D("0.00") and d.delta == D("100.00")
    n = r_dup_02("LR2", {"LR1"}, billed_amount=D("100"))
    assert n.passed and n.payable_amount == D("100.00")
    none = r_dup_02(None, {"LR1"}, billed_amount=D("100"))
    assert none.passed


def test_duplicate_by_charge_type():
    prev = {("LR1", "freight")}
    assert not r_dup_02("LR1", set(), "freight", prev, D("5")).passed
    assert r_dup_02("LR1", set(), "detention", prev, D("5")).passed


def test_extra_drops():
    ok = r_drp_01(D("1000"), 2, 1, D("1000"))
    assert ok.passed and ok.payable_amount == D("1000.00")
    none = r_drp_01(D("1000"), 1, 1, D("1000"))
    assert not none.passed and none.payable_amount == D("0.00")
    over = r_drp_01(D("3000"), 3, 1, D("1000"))
    assert not over.passed and over.payable_amount == D("2000.00") and over.delta == D("1000.00")


def test_vehicle_mismatch():
    same = r_veh_01(D("18000"), "32 ft", "32ft")
    assert same.passed
    capped = r_veh_01(D("18000"), "32ft", "20ft", rate_contract_vehicle=D("12000"))
    assert not capped.passed and capped.payable_amount == D("12000.00")
    assert capped.delta == D("6000.00")
    unknown = r_veh_01(D("18000"), "32ft", "20ft")
    assert not unknown.passed and unknown.facts["needs_review"]
    assert unknown.payable_amount == D("18000.00")
