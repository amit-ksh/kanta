from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.db import get_session
from app.enums import BillStatus, Direction
from app.models import Bill, BillLine, Message, Transporter
from app.report_amounts import totals
from app.routers.bills import VerdictCounts
from app.routers.contracts import contract_rows
from app.routers.reporting import CLOSED, ISSUES, needs_review, utc
from app.routers.reporting import router as reporting_router
from app.schemas.reporting import Money, PendingAmounts, RateLineOut, RecentBill

router = APIRouter()
router.include_router(reporting_router)
transporters = APIRouter(prefix="/api/transporters", tags=["transporters"])


class TransporterOut(PendingAmounts):
    id: str
    code: str | None
    name: str
    phone: str | None
    preferred_lang: str
    bills: int
    open_issues: int


class TransporterDetail(TransporterOut):
    gstin: str | None
    billed: Money
    payable: Money
    verdict_counts: VerdictCounts
    avg_reply_hours: float | None
    recent_bills: list[RecentBill]
    rate_lines: list[RateLineOut]


def summaries(session: Session, transporter_id: str | None = None):
    has_issue = select(BillLine.id).where(
        BillLine.bill_id == Bill.id, BillLine.verdict.in_(ISSUES),
    ).correlate(Bill).exists()
    issue = or_(Bill.status == BillStatus.PENDING_APPROVAL,
                and_(Bill.status.not_in(CLOSED), has_issue), needs_review())
    bill_totals = (select(Bill.id, Bill.transporter_id, *totals(),
                          case((issue, 1), else_=0).label("open_issues"))
                   .outerjoin(BillLine).group_by(Bill.id, Bill.transporter_id, Bill.status))
    if transporter_id is not None:
        bill_totals = bill_totals.where(Bill.transporter_id == transporter_id)
    subgroup = bill_totals.subquery()
    query = (select(Transporter, func.count(subgroup.c.id).label("bills"),
                    *(func.coalesce(func.sum(subgroup.c[key]), 0).label(key)
                      for key in ("open_issues", "billed", "payable", "savings", "held", "awaiting_info")))
             .outerjoin(subgroup, Transporter.id == subgroup.c.transporter_id)
             .group_by(Transporter.id, Transporter.code, Transporter.name, Transporter.phone,
                       Transporter.preferred_lang, Transporter.gstin)
             .order_by(Transporter.name, Transporter.id))
    if transporter_id is not None:
        query = query.where(Transporter.id == transporter_id)
    return session.execute(query).all()


def transporter_out(row) -> TransporterOut:
    t = row[0]
    return TransporterOut(id=t.id, code=t.code, name=t.name, phone=t.phone, preferred_lang=t.preferred_lang,
                          bills=row.bills, open_issues=row.open_issues, savings=row.savings,
                          held=row.held, awaiting_info=row.awaiting_info)


@transporters.get("", response_model=list[TransporterOut])
def list_transporters(session: Session = Depends(get_session)):
    return [transporter_out(row) for row in summaries(session)]


@transporters.get("/{transporter_id}", response_model=TransporterDetail)
def get_transporter(transporter_id: str, session: Session = Depends(get_session)):
    rows = summaries(session, transporter_id)
    if not rows:
        raise HTTPException(404, "Transporter not found")
    row = rows[0]
    counts = dict(session.execute(
        select(BillLine.verdict, func.count()).join(Bill).where(
            Bill.transporter_id == transporter_id, BillLine.verdict.is_not(None),
        ).group_by(BillLine.verdict)
    ).all())
    recent = session.execute(
        select(Bill.id, Bill.bill_no, Bill.created_at, Bill.status, *totals())
        .outerjoin(BillLine).where(Bill.transporter_id == transporter_id)
        .group_by(Bill.id, Bill.bill_no, Bill.created_at, Bill.status)
        .order_by(Bill.created_at.desc(), Bill.id).limit(10)
    )
    inbound = aliased(Message)
    next_reply = (select(inbound.created_at).where(
        inbound.bill_id == Message.bill_id, inbound.direction == Direction.IN, inbound.seq > Message.seq,
    ).order_by(inbound.seq).limit(1).scalar_subquery())
    reply_pairs = session.execute(
        select(func.coalesce(Message.released_at, Message.created_at), next_reply).join(Bill).where(
            Bill.transporter_id == transporter_id,
            Message.direction == Direction.OUT, Message.kind == "question", Message.status == "sent",
        )
    )
    delays = [(utc(reply) - utc(sent)).total_seconds() / 3600 for sent, reply in reply_pairs
              if reply and reply >= sent]
    contracts = contract_rows(session, transporter_id)
    return TransporterDetail(
        **transporter_out(row).model_dump(), gstin=row[0].gstin, billed=row.billed, payable=row.payable,
        verdict_counts=VerdictCounts(**counts), avg_reply_hours=sum(delays) / len(delays) if delays else None,
        recent_bills=[RecentBill(id=b.id, bill_no=b.bill_no, created_at=utc(b.created_at), status=b.status,
                                 billed=b.billed, payable=b.payable, savings=b.savings,
                                 held=b.held, awaiting_info=b.awaiting_info) for b in recent],
        rate_lines=[rate for contract in contracts for rate in contract.rate_lines],
    )


router.include_router(transporters)
