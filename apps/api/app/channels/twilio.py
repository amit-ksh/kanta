"""Twilio WhatsApp (sandbox) channel over plain httpx. See docs/whatsapp-setup.md."""

from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.channels.base import InboundMessage
from app.config import settings

API = "https://api.twilio.com/2010-04-01"
MAX_BODY = 1600


def split_body(body: str, limit: int = MAX_BODY) -> list[str]:
    """Split on paragraph/line/space boundaries so each part fits Twilio's body limit."""
    parts: list[str] = []
    rest = body
    while len(rest) > limit:
        cut = max(rest.rfind(sep, 0, limit) for sep in ("\n\n", "\n", " "))
        cut = cut if cut > limit // 2 else limit
        parts.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest or not parts:
        parts.append(rest)
    return [p for p in parts if p] or [""]


def _kind(mime: str) -> str:
    major = (mime or "").split("/")[0].lower()
    return major if major in ("image", "audio") else "document"


def status_url() -> str | None:
    """Status-callback URL derived from the configured webhook URL."""
    url = settings.twilio_webhook_url.strip()
    if not url:
        return None
    parts = urlsplit(url)
    path = parts.path.rstrip("/")
    if not path.endswith("/status"):
        path += "/status"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


class TwilioWhatsAppChannel:
    name = "twilio"

    def _auth(self) -> tuple[str, str]:
        return settings.twilio_account_sid, settings.twilio_auth_token

    def send_text(self, to: str, body: str, lang: str = "en", *, message_id: str | None = None) -> str | None:
        url = f"{API}/Accounts/{settings.twilio_account_sid}/Messages.json"
        digits = re.sub(r"\D", "", to)
        sid: str | None = None
        for part in split_body(body):
            data = {"From": settings.twilio_whatsapp_from, "To": f"whatsapp:+{digits}", "Body": part}
            if cb := status_url():
                data["StatusCallback"] = cb
            r = httpx.post(url, auth=self._auth(), data=data, timeout=30)
            if r.is_error:  # surface Twilio's own error code/message, not just the HTTP status
                raise RuntimeError(f"Twilio send failed {r.status_code}: {r.text[:300]}")
            sid = sid or r.json().get("sid")  # the first part's sid is the one tracked
        return sid

    def parse_inbound(self, form: dict) -> list[InboundMessage]:
        sid = form.get("MessageSid") or form.get("SmsMessageSid")
        if not sid:
            return []
        phone = re.sub(r"\D", "", str(form.get("From", "")))
        text = form.get("Body") or None
        try:
            count = int(form.get("NumMedia") or 0)
        except ValueError:
            count = 0
        raw = {k: v for k, v in form.items()}
        if count <= 0:
            return [InboundMessage(wa_message_id=sid, from_phone=phone, type="text", text=text, raw=raw)]
        out = []
        for i in range(count):
            mime = form.get(f"MediaContentType{i}") or ""
            out.append(InboundMessage(
                wa_message_id=sid if count == 1 else f"{sid}-{i}",
                from_phone=phone, type=_kind(mime),
                text=text if i == 0 else None,
                media_id=form.get(f"MediaUrl{i}"), mime=mime or None, raw=raw,
            ))
        return out

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        r = httpx.get(media_id, auth=self._auth(), timeout=120, follow_redirects=True)
        r.raise_for_status()
        return r.content, r.headers.get("content-type", "").split(";")[0]
