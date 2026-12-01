"""Deterministic rules. Pure functions, Decimal money, no I/O. Rule ids shown in the UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CENT = Decimal("0.01")


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    passed: bool
    payable_amount: Decimal
    delta: Decimal  # billed - payable (positive = overbilled)
    facts: dict[str, Any] = field(default_factory=dict)


def r_rate_01(billed_base: Decimal, contract_rate: Decimal) -> RuleResult:
    """Billed base freight vs contract rate. Payable is capped at the contract rate."""
    payable = min(billed_base, contract_rate)
    return RuleResult(
        "R-RATE-01",
        billed_base <= contract_rate,
        q(payable),
        q(billed_base - payable),
        {"billed": str(billed_base), "contract_rate": str(contract_rate)},
    )


def r_det_01(
    billed_detention: Decimal,
    gate_in_at: datetime | None,
    unloaded_at: datetime | None,
    free_hours: int,
    detention_per_day: Decimal,
) -> RuleResult:
    """Detention beyond free_hours, charged per started day, using gate-in -> unloaded."""
    if gate_in_at is None or unloaded_at is None:
        return RuleResult(
            "R-DET-01",
            False,
            Decimal("0.00"),
            q(billed_detention),
            {"missing": "gate_in_at/unloaded_at", "needs_evidence": True},
        )
    hours = Decimal((unloaded_at - gate_in_at).total_seconds()) / Decimal(3600)
    excess = hours - Decimal(free_hours)
    if excess <= 0:
        days = 0
    else:
        days = int(excess // 24) + (1 if excess % 24 > 0 else 0)
    allowed = q(Decimal(days) * detention_per_day)
    payable = min(billed_detention, allowed)
    return RuleResult(
        "R-DET-01",
        billed_detention <= allowed,
        q(payable),
        q(billed_detention - payable),
        {
            "gate_in_at": gate_in_at.isoformat(),
            "unloaded_at": unloaded_at.isoformat(),
            "hours_at_site": str(hours.quantize(CENT)),
            "free_hours": free_hours,
            "billable_days": days,
            "allowed": str(allowed),
        },
    )


def r_dup_02(lr_no: str | None, previously_billed_lrs: set[str], charge_type: str = "freight",
             previously_billed: set[tuple[str, str]] | None = None,
             billed_amount: Decimal = Decimal("0")) -> RuleResult:
    """Same LR (and charge type when known) billed before => payable 0."""
    if lr_no is None:
        return RuleResult("R-DUP-02", True, q(billed_amount), Decimal("0.00"), {"lr_no": None})
    if previously_billed is not None:
        dup = (lr_no, charge_type) in previously_billed
    else:
        dup = lr_no in previously_billed_lrs
    if dup:
        return RuleResult("R-DUP-02", False, Decimal("0.00"), q(billed_amount),
                          {"lr_no": lr_no, "duplicate": True})
    return RuleResult("R-DUP-02", True, q(billed_amount), Decimal("0.00"),
                      {"lr_no": lr_no, "duplicate": False})


def r_drp_01(
    billed_extra_drop: Decimal, drops: int, free_drops: int, extra_drop_rate: Decimal
) -> RuleResult:
    """Extra drops beyond free_drops, paid at extra_drop_rate each."""
    extra = max(0, drops - free_drops)
    allowed = q(Decimal(extra) * extra_drop_rate)
    payable = min(billed_extra_drop, allowed)
    return RuleResult(
        "R-DRP-01",
        billed_extra_drop <= allowed,
        q(payable),
        q(billed_extra_drop - payable),
        {
            "drops": drops, "free_drops": free_drops, "extra_drops": extra,
            "extra_drop_rate": str(extra_drop_rate), "allowed": str(allowed),
        },
    )


def r_veh_01(
    billed_amount: Decimal,
    vehicle_billed: str,
    vehicle_contract: str,
    rate_billed_vehicle: Decimal | None = None,
    rate_contract_vehicle: Decimal | None = None,
) -> RuleResult:
    """Vehicle type billed differs from the type used/contracted.

    If the billed vehicle is a pricier class than what actually ran, cap payable at the contract
    rate for the vehicle that ran (when both rates are known); otherwise flag with payable=billed
    so a human/LLM can ASK (rules never guess).
    """
    norm = lambda s: s.strip().lower().replace(" ", "")  # noqa: E731
    same = norm(vehicle_billed) == norm(vehicle_contract)
    facts: dict[str, Any] = {"billed_vehicle": vehicle_billed, "actual_vehicle": vehicle_contract}
    if same:
        return RuleResult("R-VEH-01", True, q(billed_amount), Decimal("0.00"), facts)
    if rate_contract_vehicle is not None:
        payable = min(billed_amount, rate_contract_vehicle)
        facts["capped_to_actual_vehicle_rate"] = str(rate_contract_vehicle)
        return RuleResult("R-VEH-01", False, q(payable), q(billed_amount - payable), facts)
    facts["needs_review"] = True
    return RuleResult("R-VEH-01", False, q(billed_amount), Decimal("0.00"), facts)
