"""SQLAlchemy 2 models for every table in docs/architecture.md section 4 plus inbound_event."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.config import settings
from app.enums import BillStatus, Direction, MatchBand, Verdict

JsonType = JSON().with_variant(JSONB(), "postgresql")
Money = Numeric(12, 2)


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


def _enum(e: type) -> Enum:
    return Enum(e, native_enum=False, length=32, validate_strings=True)


_last_seq = 0


def _next_message_seq(context) -> int:
    """Monotonic message order: a Postgres sequence, or max+1 on other dialects (tests)."""
    global _last_seq
    conn = context.connection
    if conn.dialect.name == "postgresql":
        return conn.execute(text("SELECT nextval('message_seq')")).scalar_one()
    stored = conn.execute(text("SELECT COALESCE(MAX(seq), 0) FROM message")).scalar_one()
    _last_seq = max(_last_seq, stored) + 1
    return _last_seq


class Base(DeclarativeBase):
    pass


class Transporter(Base):
    __tablename__ = 'transporter'
    __table_args__ = (UniqueConstraint('code', name='uq_transporter_code'),)
    code: Mapped[str | None] = mapped_column(String(100))
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    gstin: Mapped[str | None] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20), index=True)
    preferred_lang: Mapped[str] = mapped_column(String(5), default="en")


class RateContract(Base):
    __tablename__ = "rate_contract"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    transporter_id: Mapped[str] = mapped_column(ForeignKey("transporter.id"))
    name: Mapped[str] = mapped_column(String(200))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lines: Mapped[list[RateLine]] = relationship(back_populates="contract")


class RateLine(Base):
    __tablename__ = 'rate_line'
    __table_args__ = (UniqueConstraint('code', name='uq_rate_line_code'),)
    code: Mapped[str | None] = mapped_column(String(100))
    aliases: Mapped[list[str]] = mapped_column(JsonType, default=list, server_default='[]')
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    contract_id: Mapped[str] = mapped_column(ForeignKey("rate_contract.id"), index=True)
    lane_from: Mapped[str] = mapped_column(String(100))
    lane_to: Mapped[str] = mapped_column(String(100))
    vehicle_type: Mapped[str] = mapped_column(String(50))
    base_rate: Mapped[Decimal] = mapped_column(Money)
    free_hours: Mapped[int] = mapped_column(Integer, default=24)
    detention_per_day: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    free_drops: Mapped[int] = mapped_column(Integer, default=1)
    extra_drop_rate: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(settings.embedding_dim))
    contract: Mapped[RateContract] = relationship(back_populates="lines")


class Shipment(Base):
    __tablename__ = 'shipment'
    rate_line_id: Mapped[str | None] = mapped_column(ForeignKey('rate_line.id', name='fk_shipment_rate_line'))
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    lr_no: Mapped[str] = mapped_column(String(50), unique=True)
    truck_no: Mapped[str | None] = mapped_column(String(20), index=True)
    transporter_id: Mapped[str | None] = mapped_column(ForeignKey("transporter.id"))
    lane_from: Mapped[str | None] = mapped_column(String(100))
    lane_to: Mapped[str | None] = mapped_column(String(100))
    vehicle_type: Mapped[str | None] = mapped_column(String(50))
    drops: Mapped[int] = mapped_column(Integer, default=1)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gate_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))


class Bill(Base):
    __tablename__ = 'bill'
    received_via: Mapped[str | None] = mapped_column(String(20))
    audit_result: Mapped[dict | None] = mapped_column(JsonType)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    bill_no: Mapped[str | None] = mapped_column(String(50))
    bill_date: Mapped[date | None] = mapped_column(Date)
    transporter_id: Mapped[str | None] = mapped_column(ForeignKey("transporter.id"))
    status: Mapped[BillStatus] = mapped_column(_enum(BillStatus), default=BillStatus.DRAFT)
    source_phone: Mapped[str | None] = mapped_column(String(20), index=True)
    run_id: Mapped[str | None] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    lines: Mapped[list[BillLine]] = relationship(
        back_populates="bill", cascade="all, delete-orphan"
    )
    evidence: Mapped[list[Evidence]] = relationship(back_populates="bill")


class BillLine(Base):
    __tablename__ = 'bill_line'
    __table_args__ = (UniqueConstraint('bill_id', 'line_no', name='uq_bill_line_number'),)
    line_no: Mapped[int | None] = mapped_column(Integer)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    bill_id: Mapped[str] = mapped_column(ForeignKey("bill.id"), index=True)
    shipment_id: Mapped[str | None] = mapped_column(ForeignKey("shipment.id"))
    lr_no: Mapped[str | None] = mapped_column(String(50))
    charge_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text)
    billed_amount: Mapped[Decimal] = mapped_column(Money)
    payable_amount: Mapped[Decimal | None] = mapped_column(Money)
    verdict: Mapped[Verdict | None] = mapped_column(_enum(Verdict))
    confidence: Mapped[float | None] = mapped_column(Float)
    rule_ids: Mapped[list] = mapped_column(JsonType, default=list)
    explanation: Mapped[str | None] = mapped_column(Text)
    bill: Mapped[Bill] = relationship(back_populates="lines")


class StoredFile(Base):
    """File bytes kept in Postgres when STORAGE_BACKEND=db (see app/storage.py)."""

    __tablename__ = "stored_file"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    mime: Mapped[str | None] = mapped_column(String(100))
    name: Mapped[str | None] = mapped_column(Text)
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    bill_id: Mapped[str | None] = mapped_column(ForeignKey("bill.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    file_uri: Mapped[str | None] = mapped_column(Text)
    mime: Mapped[str | None] = mapped_column(String(100))
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    text: Mapped[str | None] = mapped_column(Text)
    transcript_segments: Mapped[list | None] = mapped_column(JsonType)
    transcript_words: Mapped[list | None] = mapped_column(JsonType)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_now)
    lang: Mapped[str | None] = mapped_column(String(5))
    bill: Mapped[Bill | None] = relationship(back_populates="evidence")


class ExtractedField(Base):
    __tablename__ = "extracted_field"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    value: Mapped[str | None] = mapped_column(Text)
    page: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[list | None] = mapped_column(JsonType)
    t_start: Mapped[float | None] = mapped_column(Float)
    t_end: Mapped[float | None] = mapped_column(Float)


class Match(Base):
    __tablename__ = "match"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    bill_line_id: Mapped[str] = mapped_column(ForeignKey("bill_line.id"), index=True)
    candidates: Mapped[list] = mapped_column(JsonType, default=list)
    chosen_id: Mapped[str | None] = mapped_column(String(32))
    score: Mapped[float | None] = mapped_column(Float)
    band: Mapped[MatchBand | None] = mapped_column(_enum(MatchBand))


class Message(Base):
    __tablename__ = "message"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    direction: Mapped[Direction] = mapped_column(_enum(Direction))
    channel: Mapped[str] = mapped_column(String(20))
    phone: Mapped[str | None] = mapped_column(String(20), index=True)
    bill_id: Mapped[str | None] = mapped_column(ForeignKey("bill.id"))
    lang: Mapped[str | None] = mapped_column(String(5))
    body: Mapped[str | None] = mapped_column(Text)
    media_uri: Mapped[str | None] = mapped_column(Text)
    media_mime: Mapped[str | None] = mapped_column(String(100))
    guard_result: Mapped[dict | None] = mapped_column(JsonType)
    seq: Mapped[int] = mapped_column(BigInteger, default=_next_message_seq, index=True)
    # Outbound: draft | needs_review | blocked | sent | delivery_failed. Inbound: received.
    status: Mapped[str | None] = mapped_column(String(20))
    kind: Mapped[str | None] = mapped_column(String(20))
    released_by: Mapped[str | None] = mapped_column(String(100))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    wa_message_id: Mapped[str | None] = mapped_column(String(100), index=True)
    # Meta delivery receipts: {"code": 131031, "title": "...", "message": "..."} on failure.
    delivery_error: Mapped[dict | None] = mapped_column(JsonType)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Approval(Base):
    __tablename__ = "approval"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    bill_id: Mapped[str] = mapped_column(ForeignKey("bill.id"), index=True)
    approver: Mapped[str] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Money)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ExportBatch(Base):
    __tablename__ = "export_batch"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    by: Mapped[str] = mapped_column(String(100))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    bill_ids: Mapped[list[str]] = mapped_column(JsonType)
    csv: Mapped[str] = mapped_column(Text)


class RunStep(Base):
    __tablename__ = "run_step"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    step: Mapped[str] = mapped_column(String(32))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    engine: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String(100))
    input: Mapped[dict | None] = mapped_column(JsonType)
    output: Mapped[dict | None] = mapped_column(JsonType)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class InboundEvent(Base):
    """Raw webhook payload; wa_message_id unique for idempotency."""

    __tablename__ = "inbound_event"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    wa_message_id: Mapped[str] = mapped_column(String(100), unique=True)
    payload: Mapped[dict] = mapped_column(JsonType)
    processed: Mapped[bool] = mapped_column(default=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BilledHistory(Base):
    __tablename__ = "billed_history"
    bill_no: Mapped[str] = mapped_column(String(50), primary_key=True)
    lr_no: Mapped[str] = mapped_column(String(50), primary_key=True, index=True)
    charge_type: Mapped[str] = mapped_column(String(50), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Money)


class LineOverride(Base):
    __tablename__ = "line_override"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    bill_line_id: Mapped[str] = mapped_column(ForeignKey("bill_line.id"), index=True)
    before: Mapped[dict] = mapped_column(JsonType)
    after: Mapped[dict] = mapped_column(JsonType)
    note: Mapped[str] = mapped_column(Text)
    by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
