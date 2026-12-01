"""Shared audit runner entry point for CLI, inbound channels, and Python callers."""

import asyncio
import uuid

from app.pipeline.pipeline import build_runner
from app.schemas.audit import AuditResult, InputDoc


async def run_audit(
    docs: list[InputDoc], sender_phone: str, text: str | None = None, *,
    run_id: str | None = None, bill_id: str | None = None, channel: str = "cli",
    inbound_id: str | None = None,
) -> AuditResult:
    run_id = run_id or uuid.uuid4().hex
    ctx = await build_runner().run(run_id, {
        "run_id": run_id, "bill_id": bill_id, "sender": sender_phone.lstrip("+"),
        "docs": [doc.model_dump(mode="json") for doc in docs], "text": text,
        "channel": channel, "inbound_id": inbound_id,
    })
    return AuditResult.model_validate(ctx["audit_result"])


def audit_documents(docs: list[InputDoc], sender_phone: str, text: str | None = None) -> AuditResult:
    return asyncio.run(run_audit(docs, sender_phone, text))
