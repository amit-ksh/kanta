"""Twilio WhatsApp webhooks: inbound messages and delivery status callbacks."""

import base64
import hashlib
import hmac
import logging
from urllib.parse import parse_qsl

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.channels import get_channel
from app.config import settings
from app.db import SessionLocal
from app.ingest import receive as receive_inbound
from app.models import InboundEvent
from app.routers.whatsapp import apply_status

log = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks/twilio", tags=["twilio"])

TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response/>'
STATUS_MAP = {"failed": "failed", "undelivered": "failed", "delivered": "delivered", "read": "read"}


def _public_url(request: Request, configured: str | None = None) -> str:
    if configured:
        return configured
    proto = request.headers.get("X-Forwarded-Proto") or request.url.scheme
    host = request.headers.get("X-Forwarded-Host") or request.headers.get("Host") or request.url.netloc
    query = f"?{request.url.query}" if request.url.query else ""
    return f"{proto}://{host}{request.url.path}{query}"


def signature_for(url: str, params: dict[str, str], token: str) -> str:
    data = url + "".join(k + params[k] for k in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def _valid_signature(url: str, params: dict[str, str], header: str | None) -> bool:
    if not settings.twilio_auth_token:
        log.warning("TWILIO_AUTH_TOKEN empty: skipping X-Twilio-Signature verification")
        return True
    if not header:
        return False
    return hmac.compare_digest(signature_for(url, params, settings.twilio_auth_token), header)


async def _form(request: Request) -> dict[str, str]:
    return dict(parse_qsl((await request.body()).decode("utf-8"), keep_blank_values=True))


def _configured(request: Request, suffix: str = "") -> str | None:
    base = settings.twilio_webhook_url.strip().rstrip("/")
    if not base:
        return None
    if suffix:
        return base if base.endswith(suffix) else base + suffix
    return base.removesuffix("/status")


@router.post("")
async def receive(request: Request, background: BackgroundTasks):
    form = await _form(request)
    url = _public_url(request, _configured(request))
    if not _valid_signature(url, form, request.headers.get("X-Twilio-Signature")):
        raise HTTPException(403, "bad signature")
    channel = get_channel("twilio")
    for msg in channel.parse_inbound(form):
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
    return Response(content=TWIML, media_type="text/xml")


@router.post("/status")
async def status(request: Request):
    form = await _form(request)
    url = _public_url(request, _configured(request, "/status"))
    if not _valid_signature(url, form, request.headers.get("X-Twilio-Signature")):
        raise HTTPException(403, "bad signature")
    state = (form.get("MessageStatus") or form.get("SmsStatus") or "").lower()
    if mapped := STATUS_MAP.get(state):
        st = {"id": form.get("MessageSid"), "status": mapped}
        if mapped == "failed":
            code = form.get("ErrorCode")
            st["errors"] = [{
                "code": int(code) if code and code.isdigit() else code,
                "title": f"Twilio {state}", "message": form.get("ErrorMessage"),
            }]
            log.warning("Twilio status %s sid=%s error=%s", state, st["id"], code)
        apply_status(st)
    return Response(content=TWIML, media_type="text/xml")
