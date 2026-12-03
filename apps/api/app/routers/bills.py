
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storage
from app.auth import actor_name
from app.db import get_session
from app.enums import BillStatus, Direction, Verdict
from app.line_title import line_titles
from app.models import (
    Approval,
    Bill,
    BillLine,
    ExtractedField,
    LineOverride,
    Message,
    Transporter,
)
from app.models import Evidence as StoredEvidence
from app.pipeline.steps.act import dispatch, queue_message
from app.pipeline.steps.classify import KINDS
from app.pipeline.steps.reply import approval_message, foreign_identifiers, neutral_reason
from app.public_link import public_url
from app.report_amounts import ZERO, totals
from app.schemas.audit import AuditLine, AuditResult, ClassifiedDoc
from app.schemas.core import EvidenceRef
from app.schemas.reporting import Money
from app.state import IllegalTransitionError, transition

router = APIRouter(prefix="/api/bills", tags=["bills"])
files = APIRouter(prefix="/api/files", tags=["files"])


class VerdictCounts(BaseModel):
    APPROVE: int = 0
    REDUCE: int = 0
    DISPUTE: int = 0
    HOLD: int = 0
    ASK: int = 0


class BillListItem(BaseModel):
    id: str
    bill_no: str | None
    transporter: str | None
    received_via: str | None
    line_count: int
    total_billed: Decimal
    total_payable: Decimal
    savings: Money
    held: Money
    flagged_count: int
    status: BillStatus
    created_at: datetime
    run_id: str | None
    verdict_counts: VerdictCounts
    open_questions: int
    reply_lang: Literal["en", "hi"]


class DocumentLink(ClassifiedDoc):
    evidence_id: str
    url: str
    mime: str | None


class FieldDetail(BaseModel):
    name: str
    value: str | None
    evidence: EvidenceRef


class OverrideOut(BaseModel):
    line_no: int | None
    verdict: Verdict
    payable_amount: Decimal | None
    note: str
    by: str | None
    at: datetime


class TranscriptSpan(BaseModel):
    t_start: float | None
    t_end: float | None
    text: str


class TranscriptOut(BaseModel):
    evidence_id: str
    lang: str | None
    text: str
    segments: list[TranscriptSpan]
    words: list[TranscriptSpan]


class BillMessage(BaseModel):
    id: str
    seq: int
    kind: str
    lang: str | None
    body: str
    status: Literal["draft", "needs_review", "blocked", "sent", "delivery_failed"]
    guard_reasons: list[str]
    released_by: str | None
    created_at: datetime
    guard_passed: bool
    guard_override: str | None = None
    wa_message_id: str | None = None
    delivery_error: dict | None = None
    delivered_at: datetime | None = None
    read_at: datetime | None = None


class BillDetailLine(AuditLine):
    title_en: str = ""
    title_hi: str = ""


class BillDetail(AuditResult):
    lines: list[BillDetailLine] = Field(default_factory=list)
    id: str
    status: BillStatus
    documents: list[DocumentLink] = Field(default_factory=list)
    extracted_fields: list[FieldDetail] = Field(default_factory=list)
    overrides: list[OverrideOut] = Field(default_factory=list)
    transcripts: list[TranscriptOut] = Field(default_factory=list)
    messages: list[BillMessage] = Field(default_factory=list)  # type: ignore[assignment]
    public_url: str


class ApprovalRequest(BaseModel):
    # Ignored when a login session exists (the session's display name is recorded instead).
    approver: str | None = Field(default=None, min_length=1, max_length=100, pattern=r"\S")


class LinePatch(BaseModel):
    verdict: Verdict
    payable_amount: Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)] | None
    note: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    by: str | None = Field(default=None, min_length=1, max_length=100, pattern=r"\S")


def get_row(session: Session, bill_id: str, *, lock: bool = False) -> Bill:
    bill = session.get(Bill, bill_id, with_for_update=lock)
    if bill is None:
        raise HTTPException(404, "Bill not found")
    return bill


def load_result(session: Session, bill: Bill) -> AuditResult:
    if bill.audit_result:
        return AuditResult.model_validate(bill.audit_result)
    transporter = session.get(Transporter, bill.transporter_id) if bill.transporter_id else None
    lines = [
        AuditLine(
            line_no=row.line_no or number, charge_type=row.charge_type, description=row.description,
            lr_no=row.lr_no, billed_amount=row.billed_amount, payable_amount=row.payable_amount,
            verdict=row.verdict or Verdict.ASK, rule_ids=row.rule_ids, explanation=row.explanation or "",
        )
        for number, row in enumerate(sorted(bill.lines, key=lambda line: (line.line_no or 0, line.id)), 1)
    ]
    result = AuditResult(bill_no=bill.bill_no, run_id=bill.run_id, lines=lines,
                         transporter_name=transporter.name if transporter else None)
    recalculate(result)
    return result


def recalculate(result: AuditResult) -> None:
    result.total_billed = sum((line.billed_amount for line in result.lines), Decimal("0.00"))
    result.total_payable = sum((line.payable_amount for line in result.lines if line.payable_amount is not None),
                               Decimal("0.00"))
    result.open_questions = sum(line.verdict == Verdict.ASK for line in result.lines)


def detail(session: Session, bill: Bill) -> BillDetail:
    result = load_result(session, bill)
    docs_by_path = {doc.path: doc for doc in result.documents}
    documents = []
    for row in sorted(bill.evidence, key=lambda e: (e.file_uri or "", e.id)):
        if not row.file_uri:
            continue
        url = f"/api/files/{row.id}"
        doc = docs_by_path.get(row.file_uri) or ClassifiedDoc(
            path=row.file_uri, kind=row.kind if row.kind in KINDS else "unknown", confidence=0,
            lang=row.lang if row.lang in {"en", "hi", "mixed"} else None,
        )
        documents.append(DocumentLink(
            **doc.model_dump(exclude={"path"}), path=url, url=url, evidence_id=row.id, mime=row.mime,
        ))
    stored = session.scalars(select(ExtractedField).join(StoredEvidence).where(
        StoredEvidence.bill_id == bill.id,
    ).order_by(ExtractedField.evidence_id, ExtractedField.name)).all()
    fields = [
        FieldDetail(name=row.name, value=row.value, evidence=EvidenceRef(
            evidence_id=row.evidence_id, page=row.page, bbox=row.bbox,
            t_start=row.t_start, t_end=row.t_end,
        ))
        for row in stored
    ]
    titled = []
    for line in result.lines:
        title_en, title_hi = line_titles(line.charge_type, line.description, line.lr_no)
        titled.append(BillDetailLine(**line.model_dump(), title_en=title_en, title_hi=title_hi))
    return BillDetail(
        **result.model_dump(exclude={"documents", "messages", "lines"}), lines=titled, id=bill.id, status=bill.status,
        documents=documents, extracted_fields=fields, overrides=overrides(session, bill),
        transcripts=transcripts(bill), messages=bill_messages(session, bill),
        public_url=public_url(bill.id),
    )


def overrides(session: Session, bill: Bill) -> list[OverrideOut]:
    rows = session.execute(
        select(LineOverride, BillLine.line_no).join(BillLine, LineOverride.bill_line_id == BillLine.id)
        .where(BillLine.bill_id == bill.id).order_by(LineOverride.created_at, LineOverride.id)
    ).all()
    return [
        OverrideOut(
            line_no=line_no, verdict=row.after["verdict"], payable_amount=row.after.get("payable_amount"),
            note=row.note, by=row.by, at=row.created_at,
        )
        for row, line_no in rows
    ]


def _spans(items, text_key: str) -> list[TranscriptSpan]:
    return [
        TranscriptSpan(
            t_start=item.get("start"), t_end=item.get("end"),
            text=str(item.get("text") or item.get(text_key) or "").strip(),
        )
        for item in items or [] if isinstance(item, dict)
    ]


def transcripts(bill: Bill) -> list[TranscriptOut]:
    return [
        TranscriptOut(
            evidence_id=row.id, lang=row.lang, text=row.text or "",
            segments=_spans(row.transcript_segments, "text"),
            words=_spans(row.transcript_words, "word"),
        )
        for row in sorted(bill.evidence, key=lambda e: e.id) if row.kind == "voice_note"
    ]


def message_out(row: Message) -> BillMessage:
    guard = row.guard_result or {}
    return BillMessage(
        id=row.id, seq=row.seq, kind=row.kind or guard.get("kind") or "summary", lang=row.lang,
        body=row.body or "", status=row.status or "draft",
        guard_reasons=list(guard.get("reasons") or []), released_by=row.released_by,
        created_at=row.created_at, guard_passed=bool(guard.get("passed", True)),
        guard_override=guard.get("guard_override"), wa_message_id=row.wa_message_id,
        delivery_error=row.delivery_error, delivered_at=row.delivered_at, read_at=row.read_at,
    )


def bill_messages(session: Session, bill: Bill) -> list[BillMessage]:
    rows = session.scalars(select(Message).where(
        Message.bill_id == bill.id, Message.direction == Direction.OUT,
    ).order_by(Message.seq, Message.id)).all()
    return [message_out(row) for row in rows]


@router.get("", response_model=list[BillListItem])
def list_bills(
    session: Session = Depends(get_session),
    status: Annotated[list[BillStatus] | None, Query()] = None,
):
    query = select(Bill).order_by(Bill.created_at.desc())
    rows = session.scalars(query.where(Bill.status.in_(status)) if status else query.limit(200)).all()
    amounts = {row.bill_id: row for row in session.execute(
        select(BillLine.bill_id, *totals()).where(BillLine.bill_id.in_([bill.id for bill in rows]))
        .group_by(BillLine.bill_id)
    )}
    out = []
    for bill in rows:
        result = load_result(session, bill)
        amount = amounts.get(bill.id)
        out.append(BillListItem(
            id=bill.id, bill_no=bill.bill_no, transporter=result.transporter_name,
            received_via=bill.received_via, line_count=len(result.lines),
            total_billed=result.total_billed, total_payable=result.total_payable,
            savings=amount.savings if amount else ZERO, held=amount.held if amount else ZERO,
            flagged_count=sum(line.verdict != Verdict.APPROVE for line in result.lines),
            status=bill.status, created_at=bill.created_at, run_id=bill.run_id,
            verdict_counts=VerdictCounts(**{
                verdict.value: sum(line.verdict == verdict for line in result.lines)
                for verdict in Verdict
            }),
            open_questions=result.open_questions, reply_lang=result.reply_lang,
        ))
    return out


@router.get("/{bill_id}", response_model=BillDetail)
def get_bill(bill_id: str, session: Session = Depends(get_session)):
    return detail(session, get_row(session, bill_id))


@files.get("/{evidence_id}", response_class=Response)
def get_file(evidence_id: str, session: Session = Depends(get_session)):
    row = session.get(StoredEvidence, evidence_id)
    if row is None or not row.file_uri:
        raise HTTPException(404, "File not found")
    try:
        data, _ = storage.get(row.file_uri, confine=True)
    except storage.StorageError:
        raise HTTPException(404, "File not found") from None
    safe_inline = {"application/pdf", "image/jpeg", "image/png", "image/webp",
                   "audio/ogg", "audio/mpeg", "audio/wav", "text/plain"}
    mime = row.mime if row.mime in safe_inline else "application/octet-stream"
    name = storage.display_name(row.file_uri)
    disposition = "inline" if row.mime in safe_inline else "attachment"
    if name.isascii() and '"' not in name:
        disposition += f'; filename="{name}"'
    else:
        disposition += f"; filename*=UTF-8''{quote(name)}"
    return Response(
        data, media_type=mime,
        headers={"X-Content-Type-Options": "nosniff", "Content-Length": str(len(data)),
                 "Content-Disposition": disposition},
    )


def require_current_audit(session: Session, bill: Bill) -> AuditResult:
    result = load_result(session, bill)
    if bill.run_id != result.run_id or not result.lines:
        raise HTTPException(409, "The audit has no completed line results")
    return result


def set_status(bill: Bill, target: BillStatus) -> None:
    try:
        bill.status = transition(bill.status, target)
    except IllegalTransitionError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{bill_id}/submit-approval", response_model=BillDetail)
def submit_approval(bill_id: str, session: Session = Depends(get_session)):
    bill = get_row(session, bill_id, lock=True)
    result = require_current_audit(session, bill)
    if result.open_questions:
        raise HTTPException(409, "Resolve open questions before submitting for approval")
    set_status(bill, BillStatus.PENDING_APPROVAL)
    session.commit()
    return detail(session, bill)


@router.post("/{bill_id}/approve", response_model=BillDetail)
def approve(bill_id: str, body: ApprovalRequest, request: Request, session: Session = Depends(get_session)):
    return approve_bill(bill_id, actor_name(request, body.approver), session)


def approve_bill(bill_id: str, approver: str, session: Session) -> BillDetail:
    bill = get_row(session, bill_id, lock=True)
    result = require_current_audit(session, bill)
    if result.open_questions:
        raise HTTPException(409, "Resolve open questions before approving")
    set_status(bill, BillStatus.APPROVED)
    session.add(Approval(bill_id=bill.id, approver=approver, amount=result.total_payable))
    session.flush()
    draft = approval_message(result, foreign_identifiers(session, bill.transporter_id), bill.source_phone or "")
    result.messages.append(draft)
    bill.audit_result = result.model_dump(mode="json")
    message_id = queue_message(session, bill, draft, f"{bill.id}:approval")
    session.commit()
    if message_id:
        dispatch([message_id])  # sent before replying, so the response shows the delivery status
        session.expire_all()
    return detail(session, bill)


@router.patch("/{bill_id}/lines/{line_no}", response_model=BillDetail)
def patch_line(bill_id: str, line_no: int, patch: LinePatch, request: Request, session: Session = Depends(get_session)):
    bill = get_row(session, bill_id, lock=True)
    if bill.status not in {BillStatus.AUDITED, BillStatus.WAITING_ON_TRANSPORTER, BillStatus.PENDING_APPROVAL}:
        raise HTTPException(409, "This bill is locked for line changes")
    result = require_current_audit(session, bill)
    line = next((line for line in result.lines if line.line_no == line_no), None)
    row = next((row for row in bill.lines if row.line_no == line_no), None)
    if line is None or row is None:
        raise HTTPException(404, "Line not found")
    if (patch.verdict == Verdict.ASK) != (patch.payable_amount is None):
        raise HTTPException(422, "An ASK line requires null payable. Other verdicts require an amount.")
    if patch.payable_amount is not None and patch.payable_amount > line.billed_amount:
        raise HTTPException(422, "Payable cannot exceed the billed amount")
    before = line.model_dump(mode="json", include={"verdict", "payable_amount", "explanation"})
    line.verdict = row.verdict = patch.verdict
    line.payable_amount = row.payable_amount = patch.payable_amount
    line.explanation = row.explanation = patch.note.strip()
    reason_verdict = patch.verdict
    if patch.verdict == Verdict.APPROVE and patch.payable_amount is not None and patch.payable_amount < line.billed_amount:
        reason_verdict = Verdict.REDUCE
    line.reason_en = neutral_reason(reason_verdict, "en")
    line.reason_hi = neutral_reason(reason_verdict, "hi")
    line.transporter_reason = line.reason_hi if result.reply_lang == "hi" else line.reason_en
    after = line.model_dump(mode="json", include={"verdict", "payable_amount", "explanation"})
    session.add(LineOverride(bill_line_id=row.id, before=before, after=after,
                             note=line.explanation, by=actor_name(request, patch.by, 'Controller')))
    recalculate(result)
    target = BillStatus.WAITING_ON_TRANSPORTER if result.open_questions else BillStatus.AUDITED
    if bill.status != target:
        set_status(bill, target)
    bill.audit_result = result.model_dump(mode="json")
    session.commit()
    return detail(session, bill)
