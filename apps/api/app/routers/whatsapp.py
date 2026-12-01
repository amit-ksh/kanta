import hashlib
import hmac
import json
import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.channels import WhatsAppCloudChannel
from app.config import settings
from app.db import SessionLocal
from app.ingest import receive as receive_inbound
from app.models import InboundEvent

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


@router.post("")
async def receive(request: Request, background: BackgroundTasks):
    body = await request.body()
    if not _valid_signature(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(403, "bad signature")
    payload = json.loads(body or b"{}")
    channel = WhatsAppCloudChannel()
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
