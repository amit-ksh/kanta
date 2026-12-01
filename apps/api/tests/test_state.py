import pytest

from app.enums import BillStatus as S
from app.schemas import MatchResult, band_for
from app.schemas.core import MatchCandidate
from app.state import IllegalTransitionError, transition


def test_happy_path():
    s = S.DRAFT
    for nxt in (S.AUDITED, S.PENDING_APPROVAL, S.APPROVED, S.PAID_EXPORTED):
        s = transition(s, nxt)
    assert s == S.PAID_EXPORTED


def test_waiting_loop():
    assert transition(S.AUDITED, S.WAITING_ON_TRANSPORTER) == S.WAITING_ON_TRANSPORTER
    assert transition(S.WAITING_ON_TRANSPORTER, S.AUDITED) == S.AUDITED


@pytest.mark.parametrize(
    "src,dst",
    [
        (S.DRAFT, S.APPROVED),
        (S.AUDITED, S.APPROVED),
        (S.DRAFT, S.PAID_EXPORTED),
        (S.PAID_EXPORTED, S.DRAFT),
        (S.APPROVED, S.AUDITED),
        (S.WAITING_ON_TRANSPORTER, S.APPROVED),
    ],
)
def test_illegal(src, dst):
    with pytest.raises(IllegalTransitionError):
        transition(src, dst)


def test_bands():
    assert band_for(0.85).value == "high"
    assert band_for(0.84).value == "mid"
    assert band_for(0.60).value == "mid"
    assert band_for(0.59).value == "low"
    r = MatchResult.from_candidates([MatchCandidate(id="a", label="A", score=0.4)])
    assert r.chosen_id is None and r.band.value == "low"
