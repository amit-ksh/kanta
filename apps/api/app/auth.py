"""Login wall: operator-configured accounts, HMAC-signed session tokens, per-request guard.

No signup exists. Accounts come only from the AUTH_USERS env var
(``username:scrypt$N$r$p$salt_b64$hash_b64:Display Name`` entries joined by ``;``).
With AUTH_USERS empty, auth is disabled (local dev and tests).
"""

import base64
import binascii
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import settings

log = logging.getLogger("app.auth")

TOKEN_VERSION_CLAIM = "v"
SCRYPT_MAX_N = 2**17
SCRYPT_MAXMEM = 256 * 1024 * 1024
LOGIN_LIMIT = 10
LOGIN_WINDOW_S = 600
INVALID_LOGIN = "Invalid username or password"

# Paths reachable without a session. Everything else needs a Bearer token when auth is enabled.
PUBLIC_EXACT = frozenset({"/health", "/api/auth/login"})
PUBLIC_PREFIXES = ("/api/meta/", "/api/public/bills/", "/webhooks/")


@dataclass(frozen=True)
class User:
    username: str
    display_name: str


@dataclass(frozen=True)
class _Account:
    user: User
    password_hash: str


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"), validate=True)


def _urlb64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _urlb64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str, *, n: int = 2**14, r: int = 8, p: int = 1) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32, maxmem=SCRYPT_MAXMEM)
    return f"scrypt${n}${r}${p}${_b64e(salt)}${_b64e(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        n, r, p = int(n), int(r), int(p)
        if not (1 < n <= SCRYPT_MAX_N) or n & (n - 1) or not (1 <= r <= 32) or not (1 <= p <= 16):
            return False
        expected = _b64d(digest)
        actual = hashlib.scrypt(password.encode(), salt=_b64d(salt), n=n, r=r, p=p,
                                dklen=len(expected), maxmem=SCRYPT_MAXMEM)
    except (ValueError, binascii.Error):
        return False
    return hmac.compare_digest(actual, expected)


_DUMMY_HASH = hash_password("kanta-dummy-password")


@lru_cache(maxsize=8)
def _parse_users(raw: str) -> dict[str, _Account]:
    accounts: dict[str, _Account] = {}
    for entry in raw.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split(":", 2)
        if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
            raise RuntimeError("AUTH_USERS entries must look like username:password_hash:Display Name")
        username = parts[0].strip()
        display = parts[2].strip() if len(parts) == 3 and parts[2].strip() else username
        accounts[username.casefold()] = _Account(User(username, display), parts[1].strip())
    return accounts


def accounts() -> dict[str, _Account]:
    return _parse_users(settings.auth_users)


def auth_enabled() -> bool:
    return bool(settings.auth_users.strip())


def validate_config() -> None:
    """Called at startup. Refuses to run with accounts but no signing key."""
    if not auth_enabled():
        log.warning("AUTH_USERS is empty: login is DISABLED and every API route is open. "
                    "Set AUTH_USERS and AUTH_SECRET in production.")
        return
    if not settings.auth_secret.strip():
        raise RuntimeError("AUTH_SECRET must be set when AUTH_USERS is set")
    accounts()  # raises on malformed entries


# ---- tokens ----------------------------------------------------------------

def _sign(body: str) -> str:
    return _urlb64e(hmac.new(settings.auth_secret.encode(), body.encode(), hashlib.sha256).digest())


def create_token(user: User, *, now: float | None = None) -> tuple[str, int]:
    exp = int((time.time() if now is None else now) + settings.auth_session_hours * 3600)
    payload = {"u": user.username, "exp": exp, TOKEN_VERSION_CLAIM: settings.auth_token_version}
    body = _urlb64e(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_sign(body)}", exp


def verify_token(token: str, *, now: float | None = None) -> User | None:
    try:
        body, signature = token.split(".")
        if not hmac.compare_digest(signature.encode(), _sign(body).encode()):
            return None
        payload = json.loads(_urlb64d(body))
        if payload.get(TOKEN_VERSION_CLAIM) != settings.auth_token_version:
            return None
        if int(payload["exp"]) <= (time.time() if now is None else now):
            return None
        account = accounts().get(str(payload["u"]).casefold())
    except (ValueError, KeyError, TypeError, binascii.Error):
        return None
    return account.user if account else None


# ---- brute-force guard -----------------------------------------------------

class LoginLimiter:
    """Counts failed logins per IP and per username in a sliding window (in memory, per process)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits[key]
        while hits and hits[0] <= now - LOGIN_WINDOW_S:
            hits.popleft()
        if not hits:
            self._hits.pop(key, None)
        return hits

    def blocked(self, *keys: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            return any(len(self._recent(key, now)) >= LOGIN_LIMIT for key in keys)

    def fail(self, *keys: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            for key in keys:
                self._recent(key, now)
                self._hits[key].append(now)

    def clear(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._hits.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = LoginLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


# ---- request guard ---------------------------------------------------------

def is_public(path: str) -> bool:
    return path in PUBLIC_EXACT or path.startswith(PUBLIC_PREFIXES)


def _unauthorized() -> HTTPException:
    return HTTPException(401, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def auth_guard(request: Request) -> None:
    """App-wide dependency: 401 unless the path is public or carries a valid Bearer token."""
    request.state.user = None
    if not auth_enabled():
        return
    token = _bearer(request)
    user = verify_token(token) if token else None
    if user:
        request.state.user = user
    elif not is_public(request.url.path):
        raise _unauthorized()


def session_user(request: Request) -> User | None:
    return getattr(request.state, "user", None)


def actor_name(request: Request, supplied: str | None, default: str | None = None) -> str:
    """Who is acting. The session's display name wins; the legacy body field is only used when
    auth is disabled."""
    user = session_user(request)
    if user:
        return user.display_name
    name = (supplied or default or "").strip()
    if not name:
        raise HTTPException(422, "Name of the approver is required")
    return name


# ---- routes ----------------------------------------------------------------

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    username: str
    display_name: str


class LoginResponse(BaseModel):
    token: str
    user: UserOut
    expires_at: int


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request):
    if not auth_enabled():
        raise HTTPException(404, "Login is not enabled")
    ip_key, user_key = f"ip:{client_ip(request)}", f"user:{body.username.strip().casefold()}"
    if limiter.blocked(ip_key, user_key):
        raise HTTPException(429, "Too many attempts. Try again later.", headers={"Retry-After": str(LOGIN_WINDOW_S)})
    account = accounts().get(body.username.strip().casefold())
    ok = verify_password(body.password, account.password_hash if account else _DUMMY_HASH)
    if not (account and ok):
        limiter.fail(ip_key, user_key)
        raise HTTPException(401, INVALID_LOGIN)
    limiter.clear(user_key)
    token, exp = create_token(account.user)
    return LoginResponse(token=token, user=UserOut(username=account.user.username,
                                                   display_name=account.user.display_name), expires_at=exp)


@router.get("/me", response_model=UserOut)
def me(request: Request):
    user = session_user(request)
    if not user:
        raise _unauthorized()
    return UserOut(username=user.username, display_name=user.display_name)


@router.post("/logout", status_code=204)
def logout():
    """Sessions are stateless; the client drops its token."""
    return None
