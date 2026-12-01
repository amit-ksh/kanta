
import re
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.channels import SimulatorChannel
from app.channels.base import InboundMessage
from app.db import get_session
from app.enums import Direction
from app.ingest import process_inbound
from app.models import Message

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


class AcceptedMessage(BaseModel):
    status: Literal["accepted"] = "accepted"
    wa_message_id: str
    run_id: str


class ConversationMessage(BaseModel):
    id: str
    direction: Direction
    body: str | None
    lang: str | None
    media_uri: str | None
    media_mime: str | None
    bill_id: str | None
    created_at: datetime


@router.post("/message", response_model=AcceptedMessage, include_in_schema=False)
@router.post("/messages", response_model=AcceptedMessage)
async def post_message(
    background: BackgroundTasks,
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
    run_id = uuid.uuid4().hex
    background.add_task(process_inbound, msg, SimulatorChannel(), run_id, upload=upload)
    return AcceptedMessage(wa_message_id=msg.wa_message_id, run_id=run_id)


@router.get("/conversation/{phone}", response_model=list[ConversationMessage], include_in_schema=False)
@router.get("/conversations/{phone}", response_model=list[ConversationMessage])
def conversation(phone: str, session: Session = Depends(get_session)):
    return session.scalars(select(Message).where(
        Message.phone.in_([phone.lstrip("+"), f"+{phone.lstrip('+')}"]),
        Message.channel == "simulator",
        or_(Message.direction == Direction.IN, Message.wa_message_id.is_not(None)),
    ).order_by(Message.created_at, Message.id)).all()
