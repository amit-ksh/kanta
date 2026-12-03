import pytest

from app import auth
from app.config import settings


@pytest.fixture(autouse=True)
def auth_disabled(monkeypatch):
    """Existing tests run with the login wall off, whatever the local .env says."""
    monkeypatch.setattr(settings, "auth_users", "")
    monkeypatch.setattr(settings, "auth_secret", "")
    auth.limiter.reset()
