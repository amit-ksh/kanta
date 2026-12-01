"""Signed, login-free links for a transporter to view their bill: <bill_id>.<hmac>."""

import base64
import hashlib
import hmac

from app.config import settings

_DEV_SECRET = "dev-only-public-link-secret-change-me"


def _signature(bill_id: str) -> str:
    secret = (settings.public_link_secret or _DEV_SECRET).encode()
    digest = hmac.new(secret, bill_id.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def make_token(bill_id: str) -> str:
    return f"{bill_id}.{_signature(bill_id)}"


def parse_token(token: str) -> str | None:
    """Return the bill id when the signature is valid, else None."""
    bill_id, dot, signature = token.partition(".")
    if not dot or not bill_id or not signature:
        return None
    return bill_id if hmac.compare_digest(signature, _signature(bill_id)) else None


def public_url(bill_id: str) -> str:
    return f"{settings.public_web_url.rstrip('/')}/t/{make_token(bill_id)}"
