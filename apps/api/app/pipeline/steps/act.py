
import logging
import uuid

from sqlalchemy import delete, select

from app.channels import SimulatorChannel, WhatsAppCloudChannel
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


def queue_message(session, bill: Bill, draft: AuditMessage, key: str) -> str | None:
    if not draft.guard_passed or not bill.source_phone or bill.received_via not in {"simulator", "whatsapp"}:
        return None
    old = session.scalar(select(Message).where(
        Message.bill_id == bill.id, Message.direction == Direction.OUT, Message.body == draft.body,
    ).limit(1))
    if old:
        return old.id if not old.wa_message_id else None
    message_id = uuid.uuid5(uuid.NAMESPACE_OID, key).hex
    if session.get(Message, message_id):
        return message_id
    session.add(Message(
        id=message_id, direction=Direction.OUT, channel=bill.received_via, phone=bill.source_phone,
        bill_id=bill.id, lang=draft.lang, body=draft.body,
        guard_result={"passed": True, "kind": draft.kind},
    ))
    session.flush()
    return message_id


def dispatch(message_ids: list[str]) -> list[str]:
    sent = []
    for message_id in message_ids:
        with SessionLocal() as session:
            message = session.get(Message, message_id, with_for_update=True)
            if not message or message.wa_message_id or not (message.guard_result or {}).get("passed"):
                continue
            channel = SimulatorChannel() if message.channel == "simulator" else WhatsAppCloudChannel()
            try:
                message.wa_message_id = channel.send_text(
                    message.phone, message.body, message.lang, message_id=message.id,
                )
                if message.wa_message_id is None:
                    raise RuntimeError("Channel did not acknowledge the message")
                sent.append(message.id)
            except Exception:
                log.exception("Outbound delivery failed for message %s", message_id)
                message.guard_result = {**message.guard_result, "delivery_failed": True}
            else:
                message.guard_result = {
                    k: v for k, v in message.guard_result.items() if k != "delivery_failed"
                }
            session.commit()
    return sent


def run(ctx: dict) -> StepResult:
    result = AuditResult.model_validate(ctx["audit_result"])
    with SessionLocal() as session:
        bill = session.get(Bill, ctx["bill_id"], with_for_update=True)
        bill.status = audit_status(bill.status, result.open_questions)
        bill.run_id = result.run_id
        bill.bill_no = result.bill_no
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
