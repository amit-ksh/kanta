"""Export approved payments and serve the original CSV for each batch."""

import csv
from datetime import datetime
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import actor_name
from app.db import get_session
from app.enums import BillStatus
from app.models import Approval, Bill, ExportBatch, Transporter
from app.routers.bills import ApprovalRequest, set_status

router = APIRouter(prefix="/api", tags=["exports"])


class ExportBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    by: str
    at: datetime
    bill_ids: list[str]


class CsvResponse(Response):
    media_type = "text/csv"


def csv_response(batch: ExportBatch) -> CsvResponse:
    return CsvResponse(batch.csv, headers={
        "Content-Disposition": f'attachment; filename="payments-{batch.id}.csv"',
        "Cache-Control": "no-store",
    })


def csv_text(value: str | None) -> str:
    value = value or ""
    # Quoting alone does not stop spreadsheet applications from evaluating formulas.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(
        ("\t", "\r", "\n")
    ) else value


@router.post("/bills/export", response_class=CsvResponse)
def export_bills(body: ApprovalRequest, request: Request, session: Session = Depends(get_session)):
    bills = session.scalars(
        select(Bill).where(Bill.status == BillStatus.APPROVED).order_by(Bill.id).with_for_update()
    ).all()
    if not bills:
        raise HTTPException(409, "No approved bills to export")

    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "bill_no", "transporter", "gstin", "bill_date", "total_billed", "total_payable",
        "approved_by", "approved_at", "line_count",
    ])
    for bill in bills:
        approval = session.scalar(select(Approval).where(Approval.bill_id == bill.id)
                                  .order_by(Approval.decided_at.desc(), Approval.id.desc()).limit(1))
        if not approval:
            raise HTTPException(409, "An approved bill is missing its approval record")
        transporter = session.get(Transporter, bill.transporter_id) if bill.transporter_id else None
        writer.writerow([
            csv_text(bill.bill_no), csv_text(transporter.name if transporter else None),
            csv_text(transporter.gstin if transporter else None), bill.bill_date,
            f"{sum(line.billed_amount for line in bill.lines):.2f}", f"{approval.amount:.2f}",
            csv_text(approval.approver), approval.decided_at.isoformat(), len(bill.lines),
        ])
        set_status(bill, BillStatus.PAID_EXPORTED)

    batch = ExportBatch(by=actor_name(request, body.approver), bill_ids=[bill.id for bill in bills],
                        csv=buffer.getvalue())
    session.add(batch)
    session.commit()
    return csv_response(batch)


@router.get("/exports", response_model=list[ExportBatchOut])
def list_exports(session: Session = Depends(get_session)):
    return session.scalars(select(ExportBatch).order_by(ExportBatch.at.desc(), ExportBatch.id.desc())).all()


@router.get("/exports/{batch_id}.csv", response_class=CsvResponse)
def download_export(batch_id: str, session: Session = Depends(get_session)):
    batch = session.get(ExportBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "Export batch not found")
    return csv_response(batch)
