from collections import Counter, defaultdict
from datetime import UTC, datetime, time, timedelta
from statistics import median
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import ColumnElement

from app.db import get_session
from app.enums import BillStatus, Direction, Verdict
from app.models import Bill, BillLine, Message, RunStep, Transporter
from app.report_amounts import OVERRIDDEN, SAVINGS, ZERO, totals
from app.routers.bills import VerdictCounts
from app.schemas.reporting import (
    Attention,
    AttentionKind,
    DailyAudit,
    Money,
    OpenCounts,
    SavingsRule,
    TransporterStats,
)

router = APIRouter(prefix="/api", tags=["reporting"])
INDIA = ZoneInfo("Asia/Kolkata")
CLOSED = (BillStatus.APPROVED, BillStatus.PAID_EXPORTED)
ISSUES = (Verdict.ASK, Verdict.HOLD, Verdict.DISPUTE)
RULE_LABELS = {
    "R-RATE-01": "Contract rate",
    "R-DET-01": "Detention",
    "R-DUP-02": "Duplicate charge",
    "R-DRP-01": "Extra drops",
    "R-VEH-01": "Vehicle mismatch",
    "UNATTRIBUTED": "No recorded rule",
    "MANUAL_OVERRIDE": "Manual override",
}


def utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def needs_review():
    return select(Message).where(
        Message.bill_id == Bill.id, Message.direction == Direction.OUT, Message.status == "needs_review",
    ).correlate(Bill).exists()


class DashboardOut(BaseModel):
    period_days: int
    bills_audited: int
    lines_audited: int
    total_billed: Money
    total_payable: Money
    savings: Money
    held: Money
    awaiting_info: Money
    savings_by_rule: list[SavingsRule]
    verdict_counts: VerdictCounts
    by_transporter: list[TransporterStats]
    open: OpenCounts
    median_audit_seconds: float | None
    sie_calls: int | None
    online_runs: int
    auto_decided_share: float
    daily: list[DailyAudit]
    attention: list[Attention]


def attention_for(session: Session, start: datetime, end: datetime):
    review = (select(func.count()).select_from(Message).where(
        Message.bill_id == Bill.id, Message.direction == Direction.OUT, Message.status == "needs_review",
    ).correlate(Bill).scalar_subquery())
    # Each count reflects its own unit: lines, outbound messages, or bills.
    metrics: dict[AttentionKind, ColumnElement[int]] = {
        "ask": func.count(case((and_(BillLine.verdict == Verdict.ASK, Bill.status.not_in(CLOSED)), 1))),
        "hold": func.count(case((and_(BillLine.verdict == Verdict.HOLD, Bill.status.not_in(CLOSED)), 1))),
        "dispute": func.count(case((and_(BillLine.verdict == Verdict.DISPUTE, Bill.status.not_in(CLOSED)), 1))),
        "needs_review_messages": review,
        "pending_approval": case((Bill.status == BillStatus.PENDING_APPROVAL, 1), else_=0),
    }
    rows = session.execute(
        select(Bill.id, Bill.bill_no, Bill.created_at, *(expr.label(key) for key, expr in metrics.items()))
        .outerjoin(BillLine).where(Bill.created_at >= start, Bill.created_at < end)
        .group_by(Bill.id, Bill.bill_no, Bill.created_at, Bill.status)
        .order_by(Bill.created_at.desc(), Bill.id)
    )
    counts: Counter[AttentionKind] = Counter()
    items = defaultdict(list)
    for row in rows:
        for kind in metrics:
            count = row._mapping[kind]
            if count:
                counts[kind] += count
                if len(items[kind]) < 5:
                    items[kind].append(Attention(
                        id=row.id, bill_no=row.bill_no, created_at=utc(row.created_at), kind=kind, count=count,
                    ))
    return OpenCounts(**counts), [item for kind in metrics for item in items[kind]]


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(days: Annotated[int, Query(ge=1, le=90)] = 30, session: Session = Depends(get_session)):
    today = datetime.now(INDIA).date()
    first = today - timedelta(days=days - 1)
    start = datetime.combine(first, time.min, INDIA).astimezone(UTC)
    end = datetime.combine(today + timedelta(days=1), time.min, INDIA).astimezone(UTC)
    daily = {first + timedelta(days=i): DailyAudit(date=first + timedelta(days=i)) for i in range(days)}
    audited = Bill.created_at >= start, Bill.created_at < end, BillLine.verdict.is_not(None)

    # Aggregate at bill level first so multi-line bills count once in the daily and carrier totals.
    rows = session.execute(
        select(Bill.id, Bill.created_at, Bill.run_id, Bill.transporter_id, Transporter.name,
               func.count(BillLine.id).label("lines"), *totals(),
               func.count(case((BillLine.verdict == Verdict.DISPUTE, 1))).label("disputes"),
               func.count(case((and_(BillLine.payable_amount.is_not(None), ~OVERRIDDEN), 1))).label("automatic"))
        .join(BillLine).outerjoin(Transporter).where(*audited)
        .group_by(Bill.id, Bill.created_at, Bill.run_id, Bill.transporter_id, Transporter.name)
    ).all()
    verdict_counts = dict(session.execute(
        select(BillLine.verdict, func.count()).join(Bill).where(*audited).group_by(BillLine.verdict)
    ).all())
    adjusted = session.execute(
        select(BillLine.rule_ids, SAVINGS, OVERRIDDEN).join(Bill).where(*audited, SAVINGS != ZERO)
    )
    adjustments = defaultdict(list)
    for rule_ids, delta, manual in adjusted:
        # Charge each delta once against the primary rule recorded on the decision.
        rule_id = "MANUAL_OVERRIDE" if manual else next(iter(rule_ids or ()), "UNATTRIBUTED")
        adjustments[rule_id].append(delta)

    groups = defaultdict(list)
    for row in rows:
        groups[row.transporter_id, row.name].append(row)
        day = daily[utc(row.created_at).astimezone(INDIA).date()]
        day.bills += 1
        day.billed += row.billed
        day.savings += row.savings
    by_transporter = [
        TransporterStats(transporter_id=key, name=name, bills=len(bills),
                         billed=sum((b.billed for b in bills), ZERO),
                         payable=sum((b.payable for b in bills), ZERO),
                         savings=sum((b.savings for b in bills), ZERO),
                         held=sum((b.held for b in bills), ZERO),
                         awaiting_info=sum((b.awaiting_info for b in bills), ZERO),
                         dispute_rate=sum(b.disputes for b in bills) / sum(b.lines for b in bills))
        for (key, name), bills in groups.items()
    ]

    durations: Counter[str] = Counter()
    sie_calls: Counter[str] = Counter()
    runs = (select(Bill.run_id).distinct().join(BillLine).where(*audited))
    for run_id, status, latency, output in session.execute(
        select(RunStep.run_id, RunStep.status, RunStep.latency_ms, RunStep.output)
        .where(RunStep.run_id.in_(runs))
    ):
        output = output or {}
        calls = output.get("calls") or output.get("model_calls") or []
        count = sum((call.get("engine") or "").startswith(("sie:", "llm:sie:")) for call in calls)
        if count:
            sie_calls[run_id] += count
        if status == "ok" and latency is not None:
            durations[run_id] += latency
    live_durations = [ms for run_id, ms in durations.items() if run_id in sie_calls]
    counts, attention = attention_for(session, start, end)
    lines = sum(b.lines for b in rows)
    return DashboardOut(
        period_days=days, bills_audited=len(rows), lines_audited=lines,
        total_billed=sum((b.billed for b in rows), ZERO), total_payable=sum((b.payable for b in rows), ZERO),
        savings=sum((b.savings for b in rows), ZERO),
        held=sum((b.held for b in rows), ZERO),
        awaiting_info=sum((b.awaiting_info for b in rows), ZERO),
        savings_by_rule=sorted(
            (SavingsRule(rule_id=key, label=RULE_LABELS.get(key, key), amount=sum(values, ZERO), lines=len(values))
             for key, values in adjustments.items()), key=lambda rule: (-rule.amount, rule.rule_id),
        ),
        verdict_counts=VerdictCounts(**verdict_counts),
        by_transporter=sorted(by_transporter, key=lambda row: (-row.savings, row.name or "")),
        open=counts, median_audit_seconds=median(live_durations) / 1000 if live_durations else None,
        sie_calls=sie_calls.total() if sie_calls else None, online_runs=len(sie_calls),
        auto_decided_share=sum(b.automatic for b in rows) / lines if lines else 0,
        daily=list(daily.values()), attention=attention,
    )
