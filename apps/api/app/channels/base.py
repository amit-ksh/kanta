from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class InboundMessage:
    wa_message_id: str
    from_phone: str
    type: str  # text | image | audio | document
    text: str | None = None
    media_id: str | None = None
    mime: str | None = None
    filename: str | None = None
    timestamp: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class Channel(Protocol):
    name: str

    def send_text(self, to: str, body: str, lang: str = "en", *, message_id: str | None = None) -> str | None: ...

    def parse_inbound(self, payload: dict) -> list[InboundMessage]: ...

    def download_media(self, media_id: str) -> tuple[bytes, str]: ...
