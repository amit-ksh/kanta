import hashlib
import mimetypes
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.enums import BillStatus, Verdict
from app.models import Bill, Evidence, Message, Transporter
from app.pipeline.runner import StepResult


def store_evidence(
    session, bill: Bill, data: bytes, name: str, mime: str | None, *, kind: str = "unknown",
    text: str | None = None,
) -> tuple[Evidence, bool]:
    """Persist one received file as evidence on the bill. Identical bytes reuse the stored row."""
    digest = hashlib.sha256(data).hexdigest()
    existing = session.scalar(select(Evidence).where(
        Evidence.bill_id == bill.id, Evidence.sha256 == digest,
    ).limit(1))
    if existing:
        return existing, False
    target = settings.upload_path / bill.id
    target.mkdir(parents=True, exist_ok=True)
    safe_name = Path(name).name.replace(":", "_")[:120] or "upload"
    dest = target / f"{digest}_{safe_name}"
    dest.write_bytes(data)
    row = Evidence(
        bill_id=bill.id, kind=kind or "unknown", text=text, file_uri=str(dest),
        mime=(mime or mimetypes.guess_type(safe_name)[0] or "application/octet-stream").split(";")[0],
        sha256=digest,
    )
    session.add(row)
    session.flush()
    return row, True


def run(ctx: dict) -> StepResult:
    with SessionLocal() as session:
        bill = session.get(Bill, ctx["bill_id"], with_for_update=True) if ctx["bill_id"] else None
        if bill is None:
            sender = session.scalar(select(Transporter).where(
                func.ltrim(Transporter.phone, "+") == ctx["sender"]
            )) if ctx["sender"] else None
            bill = Bill(
                source_phone=ctx["sender"] or None, run_id=ctx["run_id"],
                received_via=ctx["channel"], transporter_id=sender.id if sender else None,
            )
            session.add(bill)
            session.flush()

        target = (settings.upload_path / bill.id).resolve()
        by_hash = {e.sha256: e for e in bill.evidence}
        current = list(ctx["docs"])
        if ctx["text"] and ctx["text"].strip():
            current.append({
                "path": "chat.txt", "mime": "text/plain", "declared_kind": "chat_text",
                "content": ctx["text"],
            })
        sources = {}
        rejected = []
        inbound = session.get(Message, ctx["inbound_id"]) if ctx["inbound_id"] else None
        for doc in current:
            path = Path(doc["path"])
            data = doc["content"].encode() if "content" in doc else path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest in by_hash:
                # A file already stored for this bill (e.g. at receipt) is not a duplicate upload.
                if not path.resolve().is_relative_to(target):
                    rejected.append(path.name)
                row = by_hash[digest]
            else:
                row, _ = store_evidence(
                    session, bill, data, path.name, doc["mime"],
                    kind=doc["declared_kind"] or "unknown", text=doc.get("content"),
                )
                by_hash[digest] = row
                if "content" not in doc:
                    sources[row.id] = str(path)
            if inbound and "content" not in doc:
                inbound.media_uri = f"/api/files/{row.id}"
                inbound.media_mime = row.mime
        session.commit()
        evidence = [
            {"id": row.id, "path": row.file_uri, "source": sources.get(row.id), "mime": row.mime,
             "hint": row.kind, "lang": row.lang}
            for row in sorted(by_hash.values(), key=lambda e: (
                e.created_at.timestamp() if e.created_at else 0.0, e.id))
        ]
        ask_line_ids = []
        if bill.status == BillStatus.WAITING_ON_TRANSPORTER:
            ask_line_ids = [str(line["line_no"]) for line in (bill.audit_result or {}).get("lines", [])
                            if line["verdict"] == Verdict.ASK]
        return StepResult({
            "bill_id": bill.id, "transporter_id": bill.transporter_id, "evidence": evidence,
            "ask_line_ids": ask_line_ids,
            "rejected_duplicates": rejected,
        })
