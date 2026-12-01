
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.enums import BillStatus, Verdict
from app.models import Approval, Bill, ExtractedField, LineOverride, Transporter
from app.models import Evidence as StoredEvidence
from app.pipeline.steps.act import dispatch, queue_message
from app.pipeline.steps.classify import KINDS
from app.pipeline.steps.reply import approval_message, foreign_identifiers
from app.schemas.audit import AuditLine, AuditResult, ClassifiedDoc
from app.schemas.core import EvidenceRef
from app.state import IllegalTransitionError, transition

router = APIRouter(prefix="/api/bills", tags=["bills"])
files = APIRouter(prefix="/api/files", tags=["files"])


class BillListItem(BaseModel):
    id: str
    bill_no: str | None
    transporter: str | None
    received_via: str | None
    line_count: int
    total_billed: Decimal
    total_payable: Decimal
    flagged_count: int
    status: BillStatus
    created_at: datetime
    run_id: str | None


class DocumentLink(ClassifiedDoc):
    evidence_id: str
    url: str
    mime: str | None


class FieldDetail(BaseModel):
    name: str
    value: str | None
    evidence: EvidenceRef


class BillDetail(AuditResult):
    id: str
    status: BillStatus
    documents: list[DocumentLink] = Field(default_factory=list)
    extracted_fields: list[FieldDetail] = Field(default_factory=list)


class ApprovalRequest(BaseModel):
    approver: str = Field(min_length=1, max_length=100, pattern=r"\S")


class LinePatch(BaseModel):
    verdict: Verdict
    payable_amount: Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)] | None
    note: str = Field(min_length=1, max_length=2000, pattern=r"\S")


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
    return BillDetail(**result.model_dump(exclude={"documents"}), id=bill.id, status=bill.status,
                      documents=documents, extracted_fields=fields)


@router.get("", response_model=list[BillListItem])
def list_bills(session: Session = Depends(get_session)):
    rows = session.scalars(select(Bill).order_by(Bill.created_at.desc()).limit(200)).all()
    out = []
    for bill in rows:
        result = load_result(session, bill)
        out.append(BillListItem(
            id=bill.id, bill_no=bill.bill_no, transporter=result.transporter_name,
            received_via=bill.received_via, line_count=len(result.lines),
            total_billed=result.total_billed, total_payable=result.total_payable,
            flagged_count=sum(line.verdict != Verdict.APPROVE for line in result.lines),
            status=bill.status, created_at=bill.created_at, run_id=bill.run_id,
        ))
    return out


@router.get("/{bill_id}", response_model=BillDetail)
def get_bill(bill_id: str, session: Session = Depends(get_session)):
    return detail(session, get_row(session, bill_id))


@files.get("/{evidence_id}", response_class=FileResponse)
def get_file(evidence_id: str, session: Session = Depends(get_session)):
    row = session.get(StoredEvidence, evidence_id)
    if row is None or not row.file_uri:
        raise HTTPException(404, "File not found")
    path = Path(row.file_uri).resolve()
    if not path.is_relative_to(settings.upload_path.resolve()) or not path.is_file():
        raise HTTPException(404, "File not found")
    safe_inline = {"application/pdf", "image/jpeg", "image/png", "image/webp",
                   "audio/ogg", "audio/mpeg", "audio/wav", "text/plain"}
    mime = row.mime if row.mime in safe_inline else "application/octet-stream"
    return FileResponse(
        path, media_type=mime, filename=path.name.partition("_")[2] or path.name,
        content_disposition_type="inline" if row.mime in safe_inline else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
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
def approve(
    bill_id: str, request: ApprovalRequest, background: BackgroundTasks,
    session: Session = Depends(get_session),
):
    bill = get_row(session, bill_id, lock=True)
    result = require_current_audit(session, bill)
    if result.open_questions:
        raise HTTPException(409, "Resolve open questions before approving")
    set_status(bill, BillStatus.APPROVED)
    session.add(Approval(bill_id=bill.id, approver=request.approver.strip(), amount=result.total_payable))
    session.flush()
    draft = approval_message(result, foreign_identifiers(session, bill.transporter_id), bill.source_phone or "")
    result.messages.append(draft)
    bill.audit_result = result.model_dump(mode="json")
    message_id = queue_message(session, bill, draft, f"{bill.id}:approval")
    session.commit()
    if message_id:
        background.add_task(dispatch, [message_id])
    return detail(session, bill)


@router.patch("/{bill_id}/lines/{line_no}", response_model=BillDetail)
def patch_line(bill_id: str, line_no: int, patch: LinePatch, session: Session = Depends(get_session)):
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
    after = line.model_dump(mode="json", include={"verdict", "payable_amount", "explanation"})
    session.add(LineOverride(bill_line_id=row.id, before=before, after=after, note=line.explanation))
    recalculate(result)
    target = BillStatus.WAITING_ON_TRANSPORTER if result.open_questions else BillStatus.AUDITED
    if bill.status != target:
        set_status(bill, target)
    bill.audit_result = result.model_dump(mode="json")
    session.commit()
    return detail(session, bill)
