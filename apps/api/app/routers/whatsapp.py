import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.channels import get_channel
from app.config import settings
from app.db import SessionLocal
from app.enums import Direction
from app.ingest import receive as receive_inbound
from app.models import InboundEvent, Message

log = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks/whatsapp", tags=["whatsapp"])


@router.get("")
def verify(
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge"),
):
    if mode == "subscribe" and settings.wa_verify_token and token == settings.wa_verify_token:
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(403, "verification failed")


def _valid_signature(body: bytes, header: str | None) -> bool:
    if not settings.wa_app_secret:
        log.warning("WA_APP_SECRET empty: skipping X-Hub-Signature-256 verification")
        return True
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(settings.wa_app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def _when(raw) -> datetime:
    try:
        return datetime.fromtimestamp(int(raw), UTC)
    except (TypeError, ValueError, OSError):
        return datetime.now(UTC)


def apply_status(st: dict) -> bool:
    """Apply one Meta delivery receipt to the outbound message it refers to."""
    status, wamid = st.get("status"), st.get("id")
    if not wamid or status not in {"failed", "delivered", "read"}:
        return False
    with SessionLocal() as s:
        message = s.scalar(select(Message).where(
            Message.wa_message_id == wamid, Message.direction == Direction.OUT,
        ).with_for_update())
        if message is None:
            log.warning("WA status %s for unknown message id=%s: ignored", status, wamid)
            return False
        when = _when(st.get("timestamp"))
        if status == "failed":
            if message.delivered_at or message.read_at:
                return False  # never downgrade a delivered message
            err = (st.get("errors") or [{}])[0]
            message.status = "delivery_failed"
            message.delivery_error = {
                "code": err.get("code"), "title": err.get("title"),
                "message": err.get("message") or (err.get("error_data") or {}).get("details"),
            }
        else:
            message.delivered_at = message.delivered_at or when
            if status == "read":
                message.read_at = message.read_at or when
            if message.status == "delivery_failed":
                message.status, message.delivery_error = "sent", None
        s.commit()
    return True


@router.post("")
async def receive(request: Request, background: BackgroundTasks):
    body = await request.body()
    if not _valid_signature(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(403, "bad signature")
    payload = json.loads(body or b"{}")
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for st in change.get("value", {}).get("statuses", []):
                # Delivery receipts: sent/delivered/read/failed. Failures carry Meta's error code + reason.
                log.warning("WA status %s id=%s errors=%s", st.get("status"), st.get("id"),
                            json.dumps(st.get("errors", []), ensure_ascii=False))
                apply_status(st)
    channel = get_channel("whatsapp")
    for msg in channel.parse_inbound(payload):
        with SessionLocal() as s:
            res = s.execute(
                insert(InboundEvent)
                .values(wa_message_id=msg.wa_message_id, payload=msg.raw)
                .on_conflict_do_nothing(index_elements=["wa_message_id"])
                .returning(InboundEvent.id)
            )
            pending = res.first() is not None or s.scalar(select(InboundEvent.processed).where(
                InboundEvent.wa_message_id == msg.wa_message_id,
            )) is False
            s.commit()
        if pending:
            background.add_task(receive_inbound, msg, channel)
    return {"status": "ok"}
