"""CONTRACT between the pipeline, the eval harness and the frontend.

Owned by the supervisor. Do not change field names or meanings without updating
docs/tasks/CONTRACT.md. Adding optional fields is fine.

- Pipeline entry point (implemented in app/pipeline/entry.py):
      audit_documents(docs: list[InputDoc], sender_phone: str, text: str | None = None) -> AuditResult
- CLI (implemented in app/cli.py):
      uv run python -m app.cli audit <case_dir> [--sender +91...]   -> prints AuditResult JSON
- Ground truth (written by the synthetic data generator) uses the SAME
  AuditResult shape in data/synthetic/cases/<case_id>/expected.json, so eval
  compares like with like.
"""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.enums import MatchBand, Verdict
from app.schemas.core import EvidenceRef, MatchCandidate

DocKind = Literal[
    "bill_pdf", "bill_excel", "lr_photo", "pod_photo", "eway_bill", "voice_note", "chat_text", "unknown"
]


class InputDoc(BaseModel):
    path: str
    mime: str | None = None
    declared_kind: DocKind | None = None  # optional hint (e.g. from filename); classifier may override


class ClassifiedDoc(BaseModel):
    path: str
    kind: DocKind
    lang: Literal["en", "hi", "mixed"] | None = None
    confidence: float = Field(ge=0, le=1)


class AuditLine(BaseModel):
    line_no: int                                   # 1-based order on the bill
    charge_type: Literal["freight", "detention", "extra_drop", "loading", "toll", "other"]
    description: str | None = None
    lr_no: str | None = None
    billed_amount: Decimal
    payable_amount: Decimal | None = None          # None when verdict is ASK (not decided)
    verdict: Verdict
    rule_ids: list[str] = Field(default_factory=list)
    matched_shipment_lr: str | None = None         # None = no confident match
    matched_rate_line_code: str | None = None      # e.g. RATE-PNQ-NSK-32FT
    match_score: float | None = None
    match_band: MatchBand | None = None
    match_candidates: list[MatchCandidate] = Field(default_factory=list)
    explanation: str = ""
    # What the transporter is told about this line, in reply_lang. Never internal notes.
    transporter_reason: str = ""
    reason_en: str = ""
    reason_hi: str = ""
    evidence: list[EvidenceRef] = Field(default_factory=list)


class AuditMessage(BaseModel):
    lang: Literal["en", "hi"]
    body: str
    kind: Literal["summary", "question", "dispute"]
    guard_passed: bool
    guard_reasons: list[str] = Field(default_factory=list)
    guard_override: str | None = None              # why a lone "Controversial" verdict was overridden
    needs_review: bool = False                     # guard said "Controversial": a human may release it


class AuditResult(BaseModel):
    case_id: str | None = None
    bill_no: str | None = None
    transporter_name: str | None = None
    reply_lang: Literal["en", "hi"] = "en"
    documents: list[ClassifiedDoc] = Field(default_factory=list)
    lines: list[AuditLine] = Field(default_factory=list)
    total_billed: Decimal = Decimal("0")
    total_payable: Decimal = Decimal("0")          # sum of decided lines only
    open_questions: int = 0
    needs_human_approval: bool = True              # always True when money is committed
    messages: list[AuditMessage] = Field(default_factory=list)
    run_id: str | None = None
