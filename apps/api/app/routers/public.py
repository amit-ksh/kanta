"""Login-free transporter view of one bill, addressed by a signed token."""

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.channels.base import InboundMessage
from app.config import settings
from app.db import get_session
from app.enums import BillStatus, Verdict
from app.ingest import channel_for, receive
from app.line_title import line_titles
from app.models import Bill, BillLine, LineOverride
from app.pipeline.steps.act import CHANNELS
from app.pipeline.steps.reply import neutral_reason
from app.public_link import parse_token
from app.routers.bills import load_result
from app.schemas.audit import AuditLine

router = APIRouter(prefix="/api/public/bills", tags=["public"])
ACCEPTED_PREFIXES = ("image/", "audio/")
ACCEPTED_TYPES = {
    "application/pdf", "text/plain",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
UPLOADABLE = {BillStatus.DRAFT, BillStatus.AUDITED, BillStatus.WAITING_ON_TRANSPORTER}


class PublicLine(BaseModel):
    line_no: int
    charge_type: str
    description: str | None
    lr_no: str | None = None
    title_en: str
    title_hi: str
    billed_amount: Decimal
    payable_amount: Decimal | None
    verdict: Verdict
    reason: str
    reason_en: str
    reason_hi: str


class PublicBill(BaseModel):
    bill_no: str | None
    transporter_name: str | None
    status: BillStatus
    reply_lang: Literal["en", "hi"]
    total_billed: Decimal
    total_payable: Decimal
    open_questions: int
    lines: list[PublicLine]


class PublicUploadResult(BaseModel):
    status: Literal["queued"] = "queued"
    run_id: str | None


def bill_for(session: Session, token: str) -> Bill:
    bill_id = parse_token(token)
    bill = session.get(Bill, bill_id) if bill_id else None
    if bill is None:
        raise HTTPException(404, "Not found")
    return bill


def public_line(line: AuditLine, lang: Literal["en", "hi"]) -> PublicLine:
    reason_en = line.reason_en or (line.transporter_reason if lang == "en" else "")
    reason_hi = line.reason_hi or (line.transporter_reason if lang == "hi" else "")
    reason_en = reason_en or neutral_reason(line.verdict, "en")
    reason_hi = reason_hi or neutral_reason(line.verdict, "hi")
    title_en, title_hi = line_titles(line.charge_type, line.description, line.lr_no)
    return PublicLine(
        line_no=line.line_no, charge_type=line.charge_type, description=line.description,
        lr_no=line.lr_no, title_en=title_en, title_hi=title_hi,
        billed_amount=line.billed_amount, payable_amount=line.payable_amount, verdict=line.verdict,
        reason=reason_hi if lang == "hi" else reason_en, reason_en=reason_en, reason_hi=reason_hi,
    )


@router.get("/{token}", response_model=PublicBill)
def get_public_bill(token: str, session: Session = Depends(get_session)):
    bill = bill_for(session, token)
    result = load_result(session, bill)
    return PublicBill(
        bill_no=result.bill_no, transporter_name=result.transporter_name, status=bill.status,
        reply_lang=result.reply_lang, total_billed=result.total_billed,
        total_payable=result.total_payable, open_questions=result.open_questions,
        lines=[public_line(line, result.reply_lang) for line in result.lines],
    )


@router.post("/{token}/files", response_model=PublicUploadResult)
async def upload_public_file(
    token: str, file: UploadFile = File(...), session: Session = Depends(get_session),
):
    bill = bill_for(session, token)
    if bill.status not in UPLOADABLE or bill.received_via not in CHANNELS or not bill.source_phone:
        raise HTTPException(409, "This bill is not accepting new documents")
    has_override = session.scalar(
        select(LineOverride.id).join(BillLine, LineOverride.bill_line_id == BillLine.id)
        .where(BillLine.bill_id == bill.id).limit(1)
    )
    if has_override:
        raise HTTPException(409, "This bill is under review and is not accepting new documents")
    mime = (file.content_type or "").split(";")[0]
    if mime not in ACCEPTED_TYPES and not mime.startswith(ACCEPTED_PREFIXES):
        raise HTTPException(415, "Upload a photo, PDF, spreadsheet, text or voice file")
    data = await file.read(settings.public_upload_max_bytes + 1)
    if not data:
        raise HTTPException(422, "The file is empty")
    if len(data) > settings.public_upload_max_bytes:
        raise HTTPException(413, "The file is too large")
    msg = InboundMessage(
        wa_message_id=f"web-{uuid.uuid4().hex}", from_phone=bill.source_phone, type="document",
        mime=mime, filename=file.filename or None,
    )
    queued = await receive(msg, channel_for(bill.received_via), data, bill_id=bill.id)
    return PublicUploadResult(run_id=queued.run_id)
