"""Single source of truth for LLM / SIE structured output."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.enums import MatchBand, Verdict

HIGH_THRESHOLD = 0.85
MID_THRESHOLD = 0.60


def band_for(score: float) -> MatchBand:
    if score >= HIGH_THRESHOLD:
        return MatchBand.HIGH
    if score >= MID_THRESHOLD:
        return MatchBand.MID
    return MatchBand.LOW


class EvidenceRef(BaseModel):
    """Pointer back to where a value was read (page+bbox or audio time range)."""

    evidence_id: str | None = None
    page: int | None = None
    bbox: list[float] | None = None
    t_start: float | None = None
    t_end: float | None = None


class ChargeLine(BaseModel):
    charge_type: str = Field(description="freight | detention | extra_drop | loading | toll | other")
    description: str | None = None
    lr_no: str | None = None
    truck_no: str | None = None
    lane_from: str | None = None
    lane_to: str | None = None
    vehicle_type: str | None = None
    amount: Decimal
    quantity: Decimal | None = None
    evidence: EvidenceRef | None = None


class ExtractedLR(BaseModel):
    lr_no: str | None = None
    truck_no: str | None = None
    consignor: str | None = None
    consignee: str | None = None
    origin: str | None = None
    destination: str | None = None
    vehicle_type: str | None = None
    weight_kg: Decimal | None = None
    date: datetime | None = None
    evidence: EvidenceRef | None = None


class ExtractedPOD(BaseModel):
    lr_no: str | None = None
    truck_no: str | None = None
    gate_in_at: datetime | None = None
    unloaded_at: datetime | None = None
    received_by: str | None = None
    drops: int | None = None
    remarks: str | None = None
    evidence: EvidenceRef | None = None


class MatchCandidate(BaseModel):
    id: str
    label: str
    score: float


class MatchResult(BaseModel):
    candidates: list[MatchCandidate] = Field(default_factory=list)
    chosen_id: str | None = None
    score: float = 0.0
    band: MatchBand = MatchBand.LOW

    @classmethod
    def from_candidates(cls, candidates: list[MatchCandidate]) -> "MatchResult":
        ranked = sorted(candidates, key=lambda c: c.score, reverse=True)
        if not ranked:
            return cls()
        top = ranked[0]
        band = band_for(top.score)
        return cls(
            candidates=ranked,
            chosen_id=top.id if band != MatchBand.LOW else None,
            score=top.score,
            band=band,
        )


class LineDecision(BaseModel):
    """LLM output for one bill line. Carries no amounts: money comes from rules."""

    line_id: str
    verdict: Verdict
    rule_ids: list[str] = Field(default_factory=list)
    explanation: str
    confidence: float = Field(ge=0, le=1)
    question_for_transporter: str | None = None


class OutboundMessage(BaseModel):
    to: str
    body: str
    lang: str = Field(default="en", pattern="^(en|hi)$")
    bill_id: str | None = None
