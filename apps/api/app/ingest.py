
"""Shared background task for the WhatsApp webhook and the simulator."""

import asyncio
import logging
import mimetypes
import tempfile
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from weakref import WeakValueDictionary

from sqlalchemy import func, select

from app.channels.base import Channel, InboundMessage
from app.db import SessionLocal
from app.enums import BillStatus, Direction
from app.models import Bill, BillLine, InboundEvent, LineOverride, Message, Transporter
from app.pipeline.entry import run_audit
from app.schemas.audit import InputDoc

log = logging.getLogger(__name__)
_sender_locks: WeakValueDictionary[tuple[str, str], asyncio.Lock] = WeakValueDictionary()


def prepare_bill(msg: InboundMessage, channel: str, run_id: str, phone: str):
    with SessionLocal() as session:
        previous = session.scalar(select(Message).where(
            Message.channel == channel, Message.wa_message_id == msg.wa_message_id,
        ))
        if previous:
            bill = session.get(Bill, previous.bill_id, with_for_update=True)
            bill.run_id = run_id
            session.commit()
            return bill.id, previous.id
        recent = datetime.now(UTC) - timedelta(minutes=10)
        bill = session.scalar(select(Bill).where(
            Bill.source_phone == phone, Bill.received_via == channel, Bill.created_at >= recent,
            Bill.status.in_([BillStatus.DRAFT, BillStatus.AUDITED, BillStatus.WAITING_ON_TRANSPORTER]),
            ~select(LineOverride.id).join(BillLine).where(BillLine.bill_id == Bill.id).exists(),
        ).order_by(Bill.created_at.desc()).limit(1).with_for_update())
        if bill is None:
            transporter = session.scalar(select(Transporter).where(
                func.ltrim(Transporter.phone, "+") == phone,
            ).limit(1))
            bill = Bill(source_phone=phone, received_via=channel,
                        transporter_id=transporter.id if transporter else None)
            session.add(bill)
            session.flush()
        inbound = Message(
            direction=Direction.IN, channel=channel, phone=phone, body=msg.text,
            bill_id=bill.id, wa_message_id=msg.wa_message_id,
        )
        session.add(inbound)
        bill.run_id = run_id
        session.commit()
        return bill.id, inbound.id


def already_processed(msg, channel):
    if channel != "whatsapp":
        return False
    with SessionLocal() as session:
        return session.scalar(select(InboundEvent.processed).where(
            InboundEvent.wa_message_id == msg.wa_message_id,
        )) is True


def mark_processed(msg):
    with SessionLocal() as session:
        row = session.scalar(select(InboundEvent).where(InboundEvent.wa_message_id == msg.wa_message_id))
        if row:
            row.processed = True
            session.commit()


async def process_inbound(
    msg: InboundMessage, channel: Channel, run_id: str | None = None, *, upload: bytes | None = None,
) -> str:
    run_id = run_id or uuid.uuid4().hex
    phone = msg.from_phone.lstrip("+")
    lock = _sender_locks.setdefault((channel.name, phone), asyncio.Lock())
    async with lock:
        try:
            if await asyncio.to_thread(already_processed, msg, channel.name):
                return run_id
            with tempfile.TemporaryDirectory(prefix="freight-inbound-") as temp:
                docs = []
                mime = msg.mime
                if msg.media_id and upload is None:
                    upload, mime = await asyncio.to_thread(channel.download_media, msg.media_id)
                if upload is not None:
                    ext = mimetypes.guess_extension((mime or "").split(";")[0]) or ".bin"
                    name = Path(msg.filename or f"{msg.wa_message_id}{ext}").name.replace(":", "_")
                    path = Path(temp) / name
                    await asyncio.to_thread(path.write_bytes, upload)
                    docs.append(InputDoc(path=str(path), mime=mime))
                bill_id, inbound_id = await asyncio.to_thread(prepare_bill, msg, channel.name, run_id, phone)
                await run_audit(
                    docs, phone, msg.text, bill_id=bill_id, run_id=run_id,
                    channel=channel.name, inbound_id=inbound_id,
                )
            if channel.name == "whatsapp":
                await asyncio.to_thread(mark_processed, msg)
        except Exception:
            log.exception("Pipeline run %s failed", run_id)
    return run_id
