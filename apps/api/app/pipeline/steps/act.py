
import logging
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, select

from app.channels import get_channel
from app.db import SessionLocal
from app.enums import BillStatus, Direction
from app.models import Bill, BillLine, Match, Message
from app.pipeline.runner import StepResult
from app.schemas.audit import AuditMessage, AuditResult
from app.state import transition

log = logging.getLogger(__name__)


def audit_status(current: BillStatus, open_questions: int) -> BillStatus:
    target = BillStatus.WAITING_ON_TRANSPORTER if open_questions else BillStatus.AUDITED
    return current if current == target else transition(current, target)


CHANNELS = {"simulator", "whatsapp", "twilio"}
RETRYABLE = {"draft", "delivery_failed"}


def draft_status(draft: AuditMessage) -> str:
    if draft.guard_passed:
        return "draft"
    return "needs_review" if draft.needs_review else "blocked"


def deliverable(bill: Bill) -> bool:
    return bool(bill.source_phone) and bill.received_via in CHANNELS


def queue_message(session, bill: Bill, draft: AuditMessage, key: str) -> str | None:
    """Persist an outbound draft with its guard outcome. Returns its id when it should be sent now."""
    status = draft_status(draft)
    guard_result = {
        "passed": draft.guard_passed, "kind": draft.kind, "reasons": list(draft.guard_reasons),
        "needs_review": draft.needs_review,
    }
    if draft.guard_override:
        guard_result["guard_override"] = draft.guard_override
    matching = select(Message).where(
        Message.bill_id == bill.id, Message.direction == Direction.OUT, Message.body == draft.body,
    )
    if draft.kind == "question":
        last_inbound = select(func.max(Message.seq)).where(
            Message.bill_id == bill.id, Message.direction == Direction.IN,
        ).scalar_subquery()
        matching = matching.where(Message.seq > func.coalesce(last_inbound, 0))
    old = session.scalar(matching.order_by(Message.seq.desc()).limit(1))
    if old:
        if old.status in {"blocked", "needs_review"} and not old.released_by:
            old.status, old.guard_result = status, guard_result
        return old.id if old.status in RETRYABLE and deliverable(bill) else None
    message_id = uuid.uuid5(uuid.NAMESPACE_OID, key).hex
    if session.get(Message, message_id):
        return message_id if deliverable(bill) and status == "draft" else None
    session.add(Message(
        id=message_id, direction=Direction.OUT, channel=bill.received_via or "api",
        phone=bill.source_phone, bill_id=bill.id, lang=draft.lang, body=draft.body,
        status=status, kind=draft.kind, guard_result=guard_result,
    ))
    session.flush()
    return message_id if status == "draft" and deliverable(bill) else None


def dispatch(message_ids: list[str]) -> list[str]:
    sent = []
    for message_id in message_ids:
        with SessionLocal() as session:
            message = session.get(Message, message_id, with_for_update=True)
            if (not message or message.status not in RETRYABLE or message.channel not in CHANNELS
                    or not message.phone):
                continue
            channel = get_channel(message.channel)
            try:
                message.wa_message_id = channel.send_text(
                    message.phone, message.body, message.lang, message_id=message.id,
                )
                if message.wa_message_id is None:
                    raise RuntimeError("Channel did not acknowledge the message")
                sent.append(message.id)
            except Exception:
                log.exception("Outbound delivery failed for message %s", message_id)
                message.status = "delivery_failed"
                message.delivery_error = {"code": None, "title": "send_failed"}
            else:
                message.status = "sent"
            session.commit()
    return sent


class ReleaseError(ValueError):
    pass


def release_message(message_id: str, approver: str) -> str:
    """A human releases a guard-"controversial" message; it is then sent through its channel."""
    with SessionLocal() as session:
        message = session.get(Message, message_id, with_for_update=True)
        if message is None or message.direction != Direction.OUT:
            raise LookupError("Message not found")
        if message.status != "needs_review":
            raise ReleaseError(
                "Blocked messages cannot be released" if message.status == "blocked"
                else f"Only messages that need review can be released (status: {message.status})"
            )
        message.status = "draft"
        message.released_by = approver
        message.released_at = datetime.now(UTC)
        message.guard_result = {**(message.guard_result or {}), "released_by": approver}
        session.commit()
    dispatch([message_id])
    return message_id


def run(ctx: dict) -> StepResult:
    result = AuditResult.model_validate(ctx["audit_result"])
    with SessionLocal() as session:
        bill = session.get(Bill, ctx["bill_id"], with_for_update=True)
        bill.status = audit_status(bill.status, result.open_questions)
        bill.run_id = result.run_id
        bill.bill_no = result.bill_no
        if bill_date := ctx.get("bill_date"):
            bill.bill_date = date.fromisoformat(bill_date[:10])
        bill.transporter_id = ctx["transporter_id"]
        bill.audit_result = result.model_dump(mode="json")
        existing = {line.line_no: line for line in bill.lines}
        for line in result.lines:
            row = existing.pop(line.line_no, None)
            if row is None:
                row = BillLine(bill_id=bill.id, line_no=line.line_no)
                session.add(row)
            matched = ctx["matches"][str(line.line_no)]
            row.shipment_id = matched["shipment_id"]
            for name in ("lr_no", "charge_type", "description", "billed_amount",
                         "payable_amount", "verdict", "rule_ids", "explanation"):
                setattr(row, name, getattr(line, name))
            row.confidence = line.match_score
            session.flush()
            session.execute(delete(Match).where(Match.bill_line_id == row.id))
            session.add(Match(
                bill_line_id=row.id, candidates=matched["candidates"], chosen_id=matched["chosen_id"],
                score=line.match_score, band=line.match_band,
            ))
        for row in existing.values():
            session.execute(delete(Match).where(Match.bill_line_id == row.id))
            session.delete(row)
        queued = [
            message_id for i, message in enumerate(result.messages)
            if (message_id := queue_message(session, bill, message, f"{result.run_id}:{i}"))
        ]
        session.commit()
        status = bill.status
    return StepResult({"sent": dispatch(queued), "queued": queued, "status": status.value})
