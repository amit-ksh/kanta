
"""Simulator delivery is the persisted outbound message in the shared queue."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from app.channels.base import InboundMessage


class SimulatorChannel:
    name = "simulator"

    def send_text(
        self, to: str, body: str, lang: str = "en", *, message_id: str | None = None,
    ) -> str | None:
        return message_id

    def parse_inbound(self, payload: dict) -> list[InboundMessage]:
        return [InboundMessage(**payload)]

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        path = Path(media_id)
        return path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream"
