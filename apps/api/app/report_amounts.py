from decimal import Decimal

from sqlalchemy import and_, case, func, or_, select

from app.enums import Verdict
from app.models import BillLine, LineOverride

ZERO = Decimal("0.00")
DELTA = BillLine.billed_amount - BillLine.payable_amount
OVERRIDDEN = select(LineOverride.id).where(LineOverride.bill_line_id == BillLine.id).exists()
SAVINGS = case(
    (and_(
        BillLine.verdict.not_in((Verdict.HOLD, Verdict.ASK)),
        or_(BillLine.verdict.in_((Verdict.REDUCE, Verdict.DISPUTE)), and_(OVERRIDDEN, DELTA > ZERO)),
    ), DELTA),
    else_=ZERO,
)
PENDING_DELTA = BillLine.billed_amount - func.coalesce(BillLine.payable_amount, ZERO)
HELD = case((BillLine.verdict == Verdict.HOLD, PENDING_DELTA), else_=ZERO)
AWAITING_INFO = case((BillLine.verdict == Verdict.ASK, BillLine.billed_amount), else_=ZERO)


def totals():
    return tuple(func.coalesce(func.sum(amount), ZERO).label(name) for name, amount in (
        ("billed", BillLine.billed_amount), ("payable", BillLine.payable_amount),
        ("savings", SAVINGS), ("held", HELD), ("awaiting_info", AWAITING_INFO),
    ))
