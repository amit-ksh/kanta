from collections import defaultdict

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_session
from app.models import Bill, BillLine, Match, RateContract, RateLine, Shipment, Transporter
from app.routers.reporting import router, utc
from app.schemas.reporting import AuditReference, ContractOut, RateLineOut


def contract_rows(session: Session, transporter_id: str | None = None) -> list[ContractOut]:
    query = (select(RateContract, Transporter.name).join(Transporter).options(
        selectinload(RateContract.lines).defer(RateLine.embedding)
    ).order_by(Transporter.name, RateContract.name, RateContract.id))
    if transporter_id is not None:
        query = query.where(RateContract.transporter_id == transporter_id)
    contracts = session.execute(query).all()
    rates = {line.id: line for contract, _ in contracts for line in contract.lines}
    if not rates:
        return [ContractOut(id=c.id, name=c.name, transporter_id=c.transporter_id,
                            transporter=name, rate_lines=[]) for c, name in contracts]

    codes = {line.code: line.id for line in rates.values() if line.code}
    counts = defaultdict(int)
    audits: dict[str, dict[str, AuditReference]] = defaultdict(dict)

    def record(rate_id, bill_id, bill_no, at):
        counts[rate_id] += 1
        recent = audits[rate_id]
        if bill_id not in recent:
            recent[bill_id] = AuditReference(id=bill_id, bill_no=bill_no, created_at=utc(at))
            if len(recent) > 5:
                del recent[min(recent, key=lambda key: (recent[key].created_at, key))]

    # The audit snapshot preserves the rate cited before master data can change.
    snapshots = (select(Bill.id, Bill.bill_no, Bill.created_at, Bill.audit_result)
                 .where(Bill.audit_result.is_not(None))
                 .order_by(Bill.created_at.desc(), Bill.id).execution_options(yield_per=250))
    if transporter_id is not None:
        snapshots = snapshots.where(
            (Bill.transporter_id == transporter_id) | Bill.transporter_id.is_(None)
        )
    for bill_id, bill_no, at, result in session.execute(snapshots):
        for line in (result or {}).get("lines", []):
            if rate_id := codes.get(line.get("matched_rate_line_code")):
                record(rate_id, bill_id, bill_no, at)

    # Legacy records and uncoded rates can still have a persisted rate or shipment match.
    matches = (select(Bill.id, Bill.bill_no, Bill.created_at, Bill.audit_result, BillLine.line_no,
                      Match.chosen_id, Shipment.rate_line_id)
               .select_from(Bill).join(BillLine).outerjoin(Match).outerjoin(Shipment)
               .where(Match.chosen_id.in_(rates) | Shipment.rate_line_id.in_(rates))
               .order_by(Bill.created_at.desc(), Bill.id).execution_options(yield_per=250))
    for bill_id, bill_no, at, result, line_no, chosen, shipment_rate in session.execute(matches):
        rate = rates.get(chosen) or rates.get(shipment_rate)
        if not rate or (result and chosen != rate.id and rate.code) or any(
            line.get("line_no") == line_no and line.get("matched_rate_line_code")
            for line in (result or {}).get("lines", [])
        ):
            continue
        record(rate.id, bill_id, bill_no, at)

    def rate_line(line: RateLine, contract: RateContract, name: str):
        recent = sorted(audits[line.id].values(), key=lambda audit: (audit.created_at, audit.id), reverse=True)
        return RateLineOut(
            id=line.id, code=line.code, transporter=name, lane_from=line.lane_from, lane_to=line.lane_to,
            vehicle_type=line.vehicle_type, base_rate=line.base_rate, free_hours=line.free_hours,
            detention_per_day=line.detention_per_day, free_drops=line.free_drops,
            extra_drop_rate=line.extra_drop_rate, aliases=line.aliases,
            valid_from=utc(start) if (start := line.valid_from or contract.valid_from) else None,
            valid_to=utc(end) if (end := line.valid_to or contract.valid_to) else None,
            lines_billed=counts[line.id], last_billed_at=recent[0].created_at if recent else None,
            recent_audits=recent,
        )

    return [
        ContractOut(id=contract.id, name=contract.name, transporter_id=contract.transporter_id,
                    transporter=name, rate_lines=[rate_line(line, contract, name) for line in sorted(
                        contract.lines, key=lambda line: (line.lane_from, line.lane_to, line.vehicle_type, line.id),
                    )])
        for contract, name in contracts
    ]


@router.get("/contracts", response_model=list[ContractOut])
def list_contracts(session: Session = Depends(get_session)):
    return contract_rows(session)
