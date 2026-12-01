from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, WithJsonSchema

from app.enums import BillStatus

Money = Annotated[Decimal, WithJsonSchema({"type": "string", "format": "decimal"}, mode="serialization")]
AttentionKind = Literal["ask", "hold", "dispute", "needs_review_messages", "pending_approval"]


class PendingAmounts(BaseModel):
    savings: Money
    held: Money
    awaiting_info: Money


class Totals(PendingAmounts):
    billed: Money
    payable: Money


class AuditReference(BaseModel):
    id: str
    bill_no: str | None
    created_at: datetime


class RecentBill(AuditReference, Totals):
    status: BillStatus


class SavingsRule(BaseModel):
    rule_id: str
    label: str
    amount: Money
    lines: int


class TransporterStats(Totals):
    transporter_id: str | None
    name: str | None
    bills: int
    dispute_rate: float


class OpenCounts(BaseModel):
    ask: int = 0
    hold: int = 0
    dispute: int = 0
    needs_review_messages: int = 0
    pending_approval: int = 0


class Attention(AuditReference):
    kind: AttentionKind
    count: int


class DailyAudit(BaseModel):
    date: date
    bills: int = 0
    billed: Money = Decimal("0.00")
    savings: Money = Decimal("0.00")


class RateLineOut(BaseModel):
    id: str
    code: str | None
    transporter: str
    lane_from: str
    lane_to: str
    vehicle_type: str
    base_rate: Money
    free_hours: int
    detention_per_day: Money
    free_drops: int
    extra_drop_rate: Money
    aliases: list[str]
    valid_from: datetime | None
    valid_to: datetime | None
    lines_billed: int
    last_billed_at: datetime | None
    recent_audits: list[AuditReference]


class ContractOut(BaseModel):
    id: str
    name: str
    transporter_id: str
    transporter: str
    rate_lines: list[RateLineOut]
