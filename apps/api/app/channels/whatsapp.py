"""WhatsApp Cloud API channel (Graph API). See docs/whatsapp-setup.md step 7."""

from __future__ import annotations

import httpx

from app.channels.base import InboundMessage
from app.config import settings

GRAPH = "https://graph.facebook.com"


class WhatsAppCloudChannel:
    name = "whatsapp"

    def __init__(self) -> None:
        self.version = settings.wa_api_version

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {settings.wa_access_token}"}

    def send_text(self, to: str, body: str, lang: str = "en", *, message_id: str | None = None) -> str | None:
        url = f"{GRAPH}/{self.version}/{settings.wa_phone_number_id}/messages"
        r = httpx.post(
            url,
            headers=self._headers(),
            json={
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": body},
            },
            timeout=30,
        )
        r.raise_for_status()
        msgs = r.json().get("messages") or []
        return msgs[0]["id"] if msgs else None

    def parse_inbound(self, payload: dict) -> list[InboundMessage]:
        out: list[InboundMessage] = []
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for m in value.get("messages", []) or []:
                    t = m.get("type", "text")
                    media = m.get(t, {}) if t in ("image", "audio", "document") else {}
                    out.append(
                        InboundMessage(
                            wa_message_id=m["id"],
                            from_phone=m.get("from", ""),
                            type=t,
                            text=(m.get("text") or {}).get("body") or media.get("caption"),
                            media_id=media.get("id"),
                            mime=media.get("mime_type"),
                            filename=media.get("filename"),
                            timestamp=int(m["timestamp"]) if m.get("timestamp") else None,
                            raw=m,
                        )
                    )
        return out

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        """Two-step: GET /<media-id> for a short-lived URL, then GET that URL with the same bearer."""
        meta = httpx.get(
            f"{GRAPH}/{self.version}/{media_id}", headers=self._headers(), timeout=30
        )
        meta.raise_for_status()
        info = meta.json()
        f = httpx.get(info["url"], headers=self._headers(), timeout=120, follow_redirects=True)
        f.raise_for_status()
        return f.content, info.get("mime_type") or f.headers.get("content-type", "")
