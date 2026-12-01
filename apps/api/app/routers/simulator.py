import re
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.channels import SimulatorChannel
from app.channels.base import InboundMessage
from app.db import get_session
from app.enums import Direction
from app.ingest import receive
from app.models import Evidence, Message

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


class QueuedMessage(BaseModel):
    status: Literal["queued"] = "queued"
    wa_message_id: str
    bill_id: str
    run_id: str | None
    runs_after_seconds: float


class Attachment(BaseModel):
    name: str
    mime: str | None
    url: str


class ConversationMessage(BaseModel):
    id: str
    seq: int
    direction: Direction
    body: str | None
    lang: str | None
    status: str
    bill_id: str | None
    created_at: datetime
    attachment: Attachment | None
    media_uri: str | None
    media_mime: str | None


@router.post("/message", response_model=QueuedMessage, include_in_schema=False)
@router.post("/messages", response_model=QueuedMessage)
async def post_message(
    phone: str = Form(...),
    text: str | None = Form(None),
    file: UploadFile | None = File(None),
):
    phone = phone.strip()
    if not re.fullmatch(r"\+?\d{7,15}", phone):
        raise HTTPException(422, "Invalid sender phone")
    upload = await file.read() if file is not None else None
    if not upload and not (text and text.strip()):
        raise HTTPException(422, "Send a message or an attachment")
    msg = InboundMessage(
        wa_message_id=f"sim-{uuid.uuid4().hex}", from_phone=phone,
        type="document" if upload else "text", text=text,
        mime=file.content_type if file else None, filename=file.filename if file else None,
    )
    queued = await receive(msg, SimulatorChannel(), upload or None)
    return QueuedMessage(
        wa_message_id=queued.wa_message_id, bill_id=queued.bill_id, run_id=queued.run_id,
        runs_after_seconds=queued.runs_after_seconds,
    )


def file_name(evidence: Evidence) -> str:
    base = (evidence.file_uri or "").replace("\\", "/").rsplit("/", 1)[-1]
    return base.partition("_")[2] or base or "file"


@router.get("/conversation/{phone}", response_model=list[ConversationMessage], include_in_schema=False)
@router.get("/conversations/{phone}", response_model=list[ConversationMessage])
def conversation(phone: str, session: Session = Depends(get_session)):
    bare = phone.lstrip("+")
    rows = session.scalars(select(Message).where(
        Message.phone.in_([bare, "+" + bare]),
        Message.channel == "simulator",
        or_(Message.direction == Direction.IN, Message.status == "sent"),
    ).order_by(Message.seq, Message.id)).all()
    evidence_ids = {row.media_uri.rsplit("/", 1)[-1] for row in rows if row.media_uri}
    evidence = {e.id: e for e in session.scalars(
        select(Evidence).where(Evidence.id.in_(evidence_ids)),
    )} if evidence_ids else {}
    out = []
    for row in rows:
        stored = evidence.get(row.media_uri.rsplit("/", 1)[-1]) if row.media_uri else None
        out.append(ConversationMessage(
            id=row.id, seq=row.seq, direction=row.direction, body=row.body, lang=row.lang,
            status="received" if row.direction == Direction.IN else (row.status or "sent"),
            bill_id=row.bill_id, created_at=row.created_at, media_uri=row.media_uri,
            media_mime=row.media_mime,
            attachment=Attachment(
                name=file_name(stored) if stored else "file", mime=row.media_mime, url=row.media_uri,
            ) if row.media_uri else None,
        ))
    return out
