from enum import StrEnum


class BillStatus(StrEnum):
    DRAFT = "DRAFT"
    AUDITED = "AUDITED"
    WAITING_ON_TRANSPORTER = "WAITING_ON_TRANSPORTER"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    PAID_EXPORTED = "PAID_EXPORTED"


class Verdict(StrEnum):
    APPROVE = "APPROVE"
    REDUCE = "REDUCE"
    DISPUTE = "DISPUTE"
    HOLD = "HOLD"
    ASK = "ASK"


class MatchBand(StrEnum):
    HIGH = "high"
    MID = "mid"
    LOW = "low"


class Direction(StrEnum):
    IN = "in"
    OUT = "out"
