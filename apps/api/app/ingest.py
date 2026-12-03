"""Inbound messages from WhatsApp, the simulator and the public bill page.

Each message is stored the moment it arrives (message row, evidence file, text). The audit then
runs once per sender after `INBOUND_QUIET_SECONDS` of silence, over everything received for that
bill, so a burst of text + photos + a voice note becomes one bill and one run.
"""

import asyncio
import logging
import mimetypes
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from weakref import WeakValueDictionary

from sqlalchemy import or_, select

from app.channels import get_channel
from app.channels.base import Channel, InboundMessage
from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus, Direction
from app.models import Bill, BillLine, InboundEvent, LineOverride, Message
from app.pipeline.entry import run_audit
from app.pipeline.steps.extract import lr_number
from app.pipeline.steps.ingest import store_evidence
from app.senders import transporter_for_phone

log = logging.getLogger(__name__)
GROUPING_WINDOW = timedelta(minutes=10)
# An explicit LR reply can answer an older ASK. Other messages group with recent open bills.
GROUPABLE = [BillStatus.DRAFT, BillStatus.WAITING_ON_TRANSPORTER]


@dataclass
class Queued:
    wa_message_id: str
    bill_id: str
    run_id: str | None
    runs_after_seconds: float


@dataclass
class Batch:
    bill_id: str
    run_id: str
    channel: Channel
    phone: str
    loop: asyncio.AbstractEventLoop
    wa_ids: list[str] = field(default_factory=list)
    timer: asyncio.TimerHandle | None = None


_batches: dict[tuple[str, str], Batch] = {}
_tasks: set[asyncio.Task] = set()
_receive_locks: WeakValueDictionary[tuple[str, str], asyncio.Lock] = WeakValueDictionary()
_run_locks: WeakValueDictionary[tuple[str, str], asyncio.Lock] = WeakValueDictionary()


def channel_for(name: str) -> Channel:
    return get_channel(name)


def persist_inbound(
    msg: InboundMessage, channel: str, phone: str, upload: bytes | None, mime: str | None,
    bill_id: str | None, run_id: str,
) -> str:
    """Store one inbound message and its content on the bill; returns the bill id."""
    with SessionLocal() as session:
        previous = session.scalar(select(Message).where(
            Message.channel == channel, Message.wa_message_id == msg.wa_message_id,
        ))
        if previous and previous.bill_id:
            bill = session.get(Bill, previous.bill_id, with_for_update=True)
            bill.run_id = run_id
            session.commit()
            return bill.id
        bill = session.get(Bill, bill_id, with_for_update=True) if bill_id else None
        if bill is None:
            recent = Bill.created_at >= datetime.now(UTC) - GROUPING_WINDOW
            if upload is None and msg.text and lr_number(msg.text):
                recent = or_(recent, Bill.status == BillStatus.WAITING_ON_TRANSPORTER)
            bill = session.scalar(select(Bill).where(
                Bill.source_phone == phone, Bill.received_via == channel,
                recent,
                Bill.status.in_(GROUPABLE),
                ~select(LineOverride.id).join(BillLine).where(BillLine.bill_id == Bill.id).exists(),
            ).order_by(Bill.created_at.desc()).limit(1).with_for_update())
        if bill is None:
            transporter = transporter_for_phone(session, phone)
            bill = Bill(source_phone=phone, received_via=channel,
                        transporter_id=transporter.id if transporter else None)
            session.add(bill)
            session.flush()
        media_uri = media_mime = None
        if upload is not None:
            ext = mimetypes.guess_extension((mime or "").split(";")[0]) or ".bin"
            name = Path(msg.filename or f"{msg.wa_message_id}{ext}").name
            row, _ = store_evidence(session, bill, upload, name, mime)
            media_uri, media_mime = f"/api/files/{row.id}", row.mime
        if msg.text and msg.text.strip():
            chat, created = store_evidence(
                session, bill, msg.text.encode(), "chat.txt", "text/plain",
                kind="chat_text", text=msg.text)
            if not created:  # the same words sent again: it is now the latest message
                chat.created_at = datetime.now(UTC)
        session.add(Message(
            direction=Direction.IN, channel=channel, phone=phone, body=msg.text, bill_id=bill.id,
            wa_message_id=msg.wa_message_id, media_uri=media_uri, media_mime=media_mime,
            status="received",
        ))
        bill.run_id = run_id
        session.commit()
        return bill.id


def already_processed(msg: InboundMessage, channel: str) -> bool:
    if channel not in ("whatsapp", "twilio"):
        return False
    with SessionLocal() as session:
        return session.scalar(select(InboundEvent.processed).where(
            InboundEvent.wa_message_id == msg.wa_message_id,
        )) is True


def mark_processed(wa_ids: list[str], channel: str, bill_id: str) -> None:
    with SessionLocal() as session:
        for row in session.scalars(select(InboundEvent).where(InboundEvent.wa_message_id.in_(wa_ids))):
            row.processed = True
        for row in session.scalars(select(Message).where(
            Message.bill_id == bill_id, Message.channel == channel,
            Message.wa_message_id.in_(wa_ids), Message.status == "received",
        )):
            row.status = "processed"
        session.commit()


def _fire(key: tuple[str, str], batch: Batch) -> None:
    if _batches.get(key) is batch:
        del _batches[key]
    task = batch.loop.create_task(flush(key, batch))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def flush(key: tuple[str, str], batch: Batch) -> None:
    lock = _run_locks.setdefault(key, asyncio.Lock())
    async with lock:
        try:
            await run_audit(
                [], batch.phone, None, bill_id=batch.bill_id, run_id=batch.run_id,
                channel=batch.channel.name,
            )
            await asyncio.to_thread(mark_processed, batch.wa_ids, batch.channel.name, batch.bill_id)
        except Exception:
            log.exception("Pipeline run %s failed", batch.run_id)


async def receive(
    msg: InboundMessage, channel: Channel, upload: bytes | None = None, *, bill_id: str | None = None,
) -> Queued:
    """Store an inbound message and (re)start the sender's quiet-period timer."""
    phone = msg.from_phone.lstrip("+")
    key = (channel.name, phone)
    quiet = settings.inbound_quiet_seconds
    loop = asyncio.get_running_loop()
    lock = _receive_locks.setdefault(key, asyncio.Lock())
    async with lock:
        if await asyncio.to_thread(already_processed, msg, channel.name):
            return Queued(msg.wa_message_id, bill_id or "", None, quiet)
        mime = msg.mime
        if msg.media_id and upload is None:
            upload, mime = await asyncio.to_thread(channel.download_media, msg.media_id)
        batch = _batches.get(key)
        if batch is not None and (batch.loop is not loop or (bill_id and batch.bill_id != bill_id)):
            if batch.timer:
                batch.timer.cancel()
            if batch.loop is loop:  # a different bill was targeted: run the pending one now
                _fire(key, batch)
            else:
                del _batches[key]
            batch = None
        run_id = batch.run_id if batch else uuid.uuid4().hex
        stored_bill = await asyncio.to_thread(
            persist_inbound, msg, channel.name, phone, upload, mime,
            batch.bill_id if batch else bill_id, run_id,
        )
        if batch is None:
            batch = Batch(bill_id=stored_bill, run_id=run_id, channel=channel, phone=phone, loop=loop)
            _batches[key] = batch
        batch.wa_ids.append(msg.wa_message_id)
        if batch.timer:
            batch.timer.cancel()
        batch.timer = loop.call_later(quiet, _fire, key, batch)
    return Queued(msg.wa_message_id, batch.bill_id, batch.run_id, quiet)


def idle() -> bool:
    """True when no inbound batch is waiting for its quiet period or running."""
    return not _batches and not _tasks


async def shutdown() -> None:
    """Stop the timers. Inbound content is already stored; recovery re-queues it on startup."""
    for batch in _batches.values():
        if batch.timer:
            batch.timer.cancel()
    _batches.clear()
    if _tasks:
        await asyncio.gather(*_tasks, return_exceptions=True)


async def recover(attempts: int = 4, retry_delay: float = 1.0) -> int:
    """Re-queue inbound messages that were stored but not audited before a restart."""
    def pending():
        with SessionLocal() as session:
            return session.execute(select(
                Message.channel, Message.phone, Message.bill_id, Message.wa_message_id,
            ).where(
                Message.direction == Direction.IN, Message.status == "received",
                Message.bill_id.is_not(None), Message.channel.in_(["simulator", "whatsapp", "twilio"]),
            ).order_by(Message.seq)).all()

    # A cold start can find a suspended database (Neon wakes in a few seconds): retry briefly.
    for attempt in range(1, attempts + 1):
        try:
            rows = await asyncio.to_thread(pending)
            break
        except Exception:
            log.exception("Could not look for unprocessed inbound messages (attempt %d)", attempt)
            if attempt == attempts:
                return 0
            await asyncio.sleep(retry_delay * 2 ** (attempt - 1))
    loop = asyncio.get_running_loop()
    for channel, phone, bill_id, wa_id in rows:
        key = (channel, phone or "")
        batch = _batches.get(key)
        if batch is None or batch.bill_id != bill_id:
            batch = Batch(bill_id=bill_id, run_id=uuid.uuid4().hex, channel=channel_for(channel),
                          phone=phone or "", loop=loop)
            _batches[key] = batch
        batch.wa_ids.append(wa_id)
        if batch.timer:
            batch.timer.cancel()
        batch.timer = loop.call_later(settings.inbound_quiet_seconds, _fire, key, batch)
    return len(rows)
