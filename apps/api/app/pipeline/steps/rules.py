
"""Apply the Decimal rules to each line's matched shipment and contract rate."""

from dataclasses import asdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.enums import BillStatus, MatchBand
from app.models import Bill, BilledHistory, BillLine, RateLine, Shipment
from app.pipeline.runner import StepResult
from app.pipeline.steps.match import normalize_lr
from app.rules import RuleResult, r_det_01, r_drp_01, r_dup_02, r_rate_01, r_veh_01
from app.rules.engine import q


def _dt(value):
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


def evaluate_line(line: dict, shipment: dict, rate: dict, prev: set[tuple[str, str]],
                  rate_by_vehicle: dict[str, Decimal]) -> list[RuleResult]:
    amt = Decimal(str(line["billed_amount"]))
    ctype = line["charge_type"]
    lr = line.get("lr_no")
    results = [r_dup_02(lr, set(), ctype, prev, amt)]
    if ctype == "freight" and rate:
        results.append(r_rate_01(amt, Decimal(str(rate["base_rate"]))))
        billed_v = line.get("vehicle_type")
        actual_v = shipment.get("vehicle_type")
        if billed_v and actual_v:
            actual_rate = rate_by_vehicle.get(actual_v)
            results.append(r_veh_01(amt, billed_v, actual_v, None, actual_rate))
    elif ctype == "detention" and rate:
        results.append(r_det_01(amt, _dt(shipment.get("gate_in_at")), _dt(shipment.get("unloaded_at")),
                                rate["free_hours"], Decimal(str(rate["detention_per_day"]))))
    elif ctype == "extra_drop" and rate and shipment.get("drops") is not None:
        results.append(r_drp_01(amt, shipment["drops"], rate["free_drops"],
                                Decimal(str(rate["extra_drop_rate"]))))
    return results


def combine(billed: Decimal, results: list[RuleResult]) -> Decimal:
    return min([q(billed), *(r.payable_amount for r in results)])


def facts(session, ctx, line, match):
    ship = session.get(Shipment, match["shipment_id"]) if match["shipment_id"] else None
    rate = session.get(RateLine, match["rate_id"]) if match["rate_id"] else None
    lr = ship.lr_no if ship else line.get("lr_no")
    history = select(BilledHistory.charge_type, BilledHistory.bill_no, BilledHistory.amount).where(
        BilledHistory.lr_no == lr,
    ).order_by(BilledHistory.bill_no)
    if ctx["bill_no"]:
        history = history.where(BilledHistory.bill_no != ctx["bill_no"])
    prev = {}
    if lr:
        approved = select(BillLine.charge_type, Bill.bill_no, BillLine.billed_amount).join(Bill).where(
            BillLine.lr_no == lr, Bill.id != ctx["bill_id"],
            Bill.status.in_([BillStatus.APPROVED, BillStatus.PAID_EXPORTED]),
            BillLine.payable_amount > 0,
        ).order_by(Bill.bill_no, Bill.id)
        for kind, bill_no, amount in [*session.execute(history), *session.execute(approved)]:
            prev.setdefault((lr, kind), {"previous_bill": bill_no, "previous_amount": str(amount)})
    shipment = {k: getattr(ship, k) for k in (
        "gate_in_at", "unloaded_at", "drops", "vehicle_type",
    )} if ship else {}
    for pod in ctx["pods"]:
        if ship and pod["lr_no"] and normalize_lr(pod["lr_no"]) == normalize_lr(ship.lr_no):
            for key in ("gate_in_at", "unloaded_at", "drops"):
                if pod[key] is not None and shipment.get(key) is None:
                    shipment[key] = pod[key]
    contract = {k: getattr(rate, k) for k in (
        "base_rate", "free_hours", "detention_per_day", "free_drops", "extra_drop_rate",
    )} if rate else {}
    vehicle = line.get("vehicle_type")
    if ship and not vehicle:
        reported = {
            ref["vehicle_type"] for ref in ctx["refs"]
            if ref.get("vehicle_type") and normalize_lr(ref.get("lr_no")) == normalize_lr(ship.lr_no)
        }
        if len(reported) == 1:
            vehicle = next(iter(reported))
    by_vehicle = {ship.vehicle_type: rate.base_rate} if ship and rate and ship.vehicle_type else {}
    return {**line, "lr_no": lr, "vehicle_type": vehicle}, shipment, contract, prev, by_vehicle


def run(ctx: dict) -> StepResult:
    out = []
    with SessionLocal() as session:
        for line in ctx["lines"]:
            match = {}
            if "matches" in ctx:
                match = ctx["matches"][line["line_id"]]
                line, shipment, rate, prev, by_vehicle = facts(session, ctx, line, match)
                uncertain = match["band"] != MatchBand.HIGH or (
                    line["charge_type"] in {"freight", "detention", "extra_drop"} and not rate
                ) or (line["charge_type"] == "extra_drop" and shipment.get("drops") is None)
            else:
                shipment = ctx.get("shipments", {}).get(line.get("lr_no"), {})
                rate = ctx.get("rate", {})
                prev = {tuple(pair): {} for pair in ctx.get("previously_billed", [])}
                by_vehicle = {k: Decimal(str(v)) for k, v in ctx.get("rate_by_vehicle", {}).items()}
                uncertain = False
            results = evaluate_line(line, shipment, rate, set(prev), by_vehicle)
            duplicate = results[0]
            if not duplicate.passed:
                duplicate.facts.update(prev[(line.get("lr_no"), line["charge_type"])])
            billed = q(Decimal(str(line["billed_amount"])))
            out.append({
                "line_id": line["line_id"], "billed_amount": str(billed),
                "charge_type": line["charge_type"], "lr_no": line.get("lr_no"),
                "rate_code": match.get("rate_code"), "match_score": match.get("score"),
                "match_query": match.get("query"),
                "payable_amount": str(combine(billed, results)), "uncertain": uncertain,
                "rules": [{**asdict(r), "payable_amount": str(r.payable_amount), "delta": str(r.delta)}
                          for r in results],
            })
    return StepResult({"rule_results": out})
