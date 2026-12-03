"""Sender phone -> transporter lookup, with an optional tester override map."""

import re

from sqlalchemy import func, or_, select

from app.config import settings
from app.models import Transporter


def digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def sender_map() -> dict[str, str]:
    """WA_TEST_SENDER_MAP="msisdn=CODE,msisdn=CODE" -> {digits: transporter code or id}."""
    out = {}
    for pair in settings.wa_test_sender_map.split(","):
        number, _, target = pair.partition("=")
        if digits(number) and target.strip():
            out[digits(number)] = target.strip()
    return out


def transporter_for_phone(session, phone: str | None) -> Transporter | None:
    number = digits(phone)
    if not number:
        return None
    if target := sender_map().get(number):
        found = session.scalar(select(Transporter).where(
            or_(Transporter.code == target, Transporter.id == target)).limit(1))
        if found:
            return found
    return session.scalar(select(Transporter).where(
        func.ltrim(Transporter.phone, "+") == number).limit(1))
