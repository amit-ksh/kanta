"""Bill status state machine. Illegal transitions raise."""

from app.enums import BillStatus as S

ALLOWED: dict[S, frozenset[S]] = {
    S.DRAFT: frozenset({S.AUDITED, S.WAITING_ON_TRANSPORTER}),
    S.AUDITED: frozenset({S.PENDING_APPROVAL, S.WAITING_ON_TRANSPORTER}),
    S.WAITING_ON_TRANSPORTER: frozenset({S.DRAFT, S.AUDITED}),
    S.PENDING_APPROVAL: frozenset({S.APPROVED, S.WAITING_ON_TRANSPORTER, S.AUDITED}),
    S.APPROVED: frozenset({S.PAID_EXPORTED}),
    S.PAID_EXPORTED: frozenset(),
}

# Statuses in which money-related messages may be sent to the transporter.
MONEY_MESSAGE_STATUSES = frozenset({S.APPROVED, S.PAID_EXPORTED})


class IllegalTransitionError(ValueError):
    pass


def can_transition(src: S, dst: S) -> bool:
    return dst in ALLOWED[src]


def transition(src: S, dst: S) -> S:
    if not can_transition(src, dst):
        raise IllegalTransitionError(f"Illegal bill transition {src.value} -> {dst.value}")
    return dst
