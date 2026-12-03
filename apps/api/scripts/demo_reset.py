"""Reset the dev database to a clean, realistic demo state.

The database is whatever DATABASE_URL points at (env var wins over .env), so a hosted DB can be
seeded with: DATABASE_URL=<neon url> STORAGE_BACKEND=db uv run python scripts/demo_reset.py ...

    uv run python scripts/demo_reset.py [--online | --online-demos] [--live CASE_ID ...] [--yes]

1. wipes transactional and master data (bills, evidence, messages, runs, approvals, transporters ...)
   and the stored files,
2. re-seeds master data (scripts/seed.py),
3. sends each chosen case through the real inbound path (persist_inbound + the audit pipeline,
   run synchronously) as simulator messages from the transporter's phone,
4. moves some bills through the state machine with the real service functions and spreads
   created_at over the last ~10 days so the inbox looks like history.
"""

import argparse
import asyncio
import importlib.util
import json
import mimetypes
import re
import shutil
import sys
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.channels.base import InboundMessage  # noqa: E402
from app.config import REPO_ROOT, settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.ingest import mark_processed, persist_inbound  # noqa: E402
from app.models import (  # noqa: E402
    Approval,
    Base,
    Bill,
    Evidence,
    Message,
    RunStep,
    Transporter,
)
from app.pipeline.entry import run_audit  # noqa: E402

CASES_DIR = REPO_ROOT / "data" / "synthetic" / "cases"
APPROVER = "Priya (Finance)"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "db"}
CHANNEL = "simulator"

# Transactional tables, then master data. Both are wiped so the DB matches master.json exactly
# after the re-seed (no stale transporters or shipments from earlier experiments).
TRANSACTIONAL = (
    "line_override", "match", "extracted_field", "message", "approval", "evidence",
    "bill_line", "run_step", "inbound_event", "bill", "export_batch",
    "stored_file",
)
MASTER = ("shipment", "rate_line", "rate_contract", "billed_history", "transporter")
WIPED = TRANSACTIONAL + MASTER

DEMO_CASES = [
    "demo-01-messy-ref", "demo-02-detention-hold", "demo-03-ask", "demo-04-duplicate",
    "demo-05-clean",
]
# case id -> status to move to after the audit. None = leave as the audit left it.
BACKGROUND = {
    "case-001-clean": "APPROVED",               # SRR, English, two lines
    "case-006-clean": "APPROVED",               # VAC, Hindi reply
    "case-009-clean": "APPROVED",               # DGX, English
    "case-028-clean": "APPROVED",               # DGX, Hinglish chat, Hindi reply
    "case-007-detention-beyond-free": "PENDING_APPROVAL",  # VAC, detention REDUCE
    "case-008-extra-drop": "PENDING_APPROVAL",  # DGX, extra drop REDUCE, Hindi
    "case-019-rate-overcharge": "PENDING_APPROVAL",  # DGX, rate overcharge REDUCE, Hindi
    "case-013-no-match-lane": None,             # SRR, ASK -> waiting on transporter
    "case-017-detention-within-free": None,     # DGX, HOLD
    "case-032-duplicate": None,                 # SRR, DISPUTE
}
KIND_ORDER = {"bill": 0, "voice": 2}


@dataclass
class Loaded:
    case_id: str
    bill_id: str
    note: str = ""


def db_info() -> tuple[str, str]:
    url = make_url(settings.database_url)
    return url.host or "", url.database or ""


def wipe(bind=None) -> list[str]:
    """Delete all transactional and master rows in one transaction; returns the tables wiped."""
    bind = bind or SessionLocal.kw["bind"]
    tables = [Base.metadata.tables[name] for name in WIPED]
    with bind.begin() as conn:
        if conn.dialect.name == "postgresql":
            names = ", ".join(f'"{t.name}"' for t in tables)
            conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
            conn.execute(text("ALTER SEQUENCE IF EXISTS message_seq RESTART"))
        else:
            for table in Base.metadata.sorted_tables[::-1]:
                if table.name in WIPED:
                    conn.execute(table.delete())
    return [t.name for t in tables]


def clear_uploads() -> int:
    """Remove stored evidence files (one 32-hex directory per bill) from the upload dir."""
    root = settings.upload_path
    removed = 0
    if root.is_dir():
        for child in root.iterdir():
            if child.is_dir() and re.fullmatch(r"[0-9a-f]{32}", child.name):
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
    return removed


def run_seed() -> None:
    spec = importlib.util.spec_from_file_location("seed", Path(__file__).with_name("seed.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()


def sidecar(path: Path) -> str | None:
    side = path.parent / "_sidecar" / (path.name + ".text.txt")
    return side.read_text(encoding="utf-8-sig") if side.is_file() else None


def case_phone(case_dir: Path) -> str:
    expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8-sig"))
    with SessionLocal() as session:
        rows = session.scalars(select(Transporter)).all()
    by_name = {row.name: row for row in rows}
    prefix = (expected.get("bill_no") or "").split("/")[0]
    transporter = by_name.get(expected.get("transporter_name")) or next(
        (row for row in rows if row.code == prefix), None)
    if transporter is None or not transporter.phone:
        raise RuntimeError(f"No transporter phone for case {case_dir.name}")
    return transporter.phone.lstrip("+")


def inbound_parts(case_dir: Path) -> list[tuple[str, Path | None, str | None]]:
    """(name, file, chat text) in send order: bill and photos, then voice, then the chat text."""
    inputs = case_dir / "input"
    files = sorted(
        (p for p in inputs.iterdir() if p.is_file() and p.name != "chat.txt"),
        key=lambda p: (KIND_ORDER.get(
            "voice" if p.suffix.lower() in {".mp3", ".ogg", ".wav", ".m4a"} else
            "bill" if p.stem.startswith("bill") else "", 1), p.name),
    )
    parts = [(p.name, p, None) for p in files]
    chat = inputs / "chat.txt"
    if chat.is_file():
        parts.append(("chat.txt", None, chat.read_text(encoding="utf-8-sig")))
    return parts


def shift_history(bill_id: str, delta: timedelta) -> None:
    """Move everything belonging to a bill `delta` into the past."""
    with SessionLocal() as session:
        bill = session.get(Bill, bill_id)
        run_ids = {bill.run_id} if bill.run_id else set()
        bill.created_at -= delta
        for row in session.scalars(select(Message).where(Message.bill_id == bill_id)):
            row.created_at -= delta
            if row.released_at:
                row.released_at -= delta
        for row in session.scalars(select(Evidence).where(Evidence.bill_id == bill_id)):
            row.created_at -= delta
        for row in session.scalars(select(Approval).where(Approval.bill_id == bill_id)):
            row.decided_at -= delta
        if run_ids:
            for row in session.scalars(select(RunStep).where(RunStep.run_id.in_(run_ids))):
                row.created_at -= delta
        session.commit()


def load_case(case_id: str, online: bool) -> str:
    """Send one case through the real inbound path and audit it synchronously."""
    case_dir = CASES_DIR / case_id
    phone = case_phone(case_dir)
    run_id = uuid.uuid4().hex
    bill_id = None
    wa_ids = []
    for name, path, chat in inbound_parts(case_dir):
        wa_id = f"sim-{uuid.uuid4().hex}"
        mime = mimetypes.guess_type(name)[0] if path else None
        msg = InboundMessage(
            wa_message_id=wa_id, from_phone="+" + phone, type="document" if path else "text",
            text=chat, mime=mime, filename=name if path else None,
        )
        bill_id = persist_inbound(
            msg, CHANNEL, phone, path.read_bytes() if path else None, mime, bill_id, run_id)
        wa_ids.append(wa_id)
        if path and not online and (text_ := sidecar(path)) is not None:
            # Offline OCR/ASR stand-in: the same sidecar text the CLI path reads.
            with SessionLocal() as session:
                row = session.scalar(select(Evidence).where(
                    Evidence.bill_id == bill_id, Evidence.file_uri.like(f"%\\_{name}", escape="\\"),
                ))
                if row is not None:
                    row.text = text_
                    session.commit()
    asyncio.run(run_audit([], phone, None, bill_id=bill_id, run_id=run_id, channel=CHANNEL))
    mark_processed(wa_ids, CHANNEL, bill_id)
    return bill_id


def move_status(bill_id: str, target: str | None) -> None:
    from app.routers import bills  # imported late: pulls in the whole API

    if target is None:
        return
    with SessionLocal() as session:
        if target == "PENDING_APPROVAL":
            bills.submit_approval(bill_id, session)
        elif target == "APPROVED":
            bills.submit_approval(bill_id, session)
            bills.approve(bill_id, bills.ApprovalRequest(approver=APPROVER), session)


def bill_row(bill_id: str) -> dict:
    from app.routers import bills

    with SessionLocal() as session:
        bill = session.get(Bill, bill_id)
        detail = bills.detail(session, bill)
        counts = {}
        for line in detail.lines:
            counts[line.verdict.value] = counts.get(line.verdict.value, 0) + 1
        return {
            "bill_no": detail.bill_no or "-", "transporter": detail.transporter_name or "-",
            "status": bill.status.value, "verdicts": " ".join(f"{k}x{v}" for k, v in counts.items()),
            "lang": detail.reply_lang, "url": detail.public_url,
            "lines": [line.verdict.value for line in detail.lines],
        }


def build_plan(live: list[str]) -> list[tuple[str, str | None]]:
    """Oldest first: background history, then the demo cases."""
    known = set(DEMO_CASES) | set(BACKGROUND)
    for case_id in live:
        if case_id not in known:
            raise SystemExit(f"--live: unknown case {case_id!r}. Choose from: {', '.join(sorted(known))}")
    plan = [(c, t) for c, t in BACKGROUND.items() if c not in live]
    plan += [(c, None) for c in DEMO_CASES if c not in live]
    return plan


def spread(plan: list[tuple[str, str | None]]) -> dict[str, timedelta]:
    """How far into the past each case's bill should sit: ~9.5 days back up to ~1 hour back."""
    background = [c for c, _ in plan if c in BACKGROUND]
    demo = [c for c, _ in plan if c in DEMO_CASES]
    ages = {}
    for i, case_id in enumerate(background):
        ages[case_id] = timedelta(days=9.5 - 8 * i / max(len(background) - 1, 1), minutes=17 * i)
    for i, case_id in enumerate(demo):
        ages[case_id] = timedelta(hours=len(demo) - i + 0.4)
    return ages


def reset(
    plan: list[tuple[str, str | None]], online: bool, log=print, *, online_demos: bool = False,
) -> tuple[list[Loaded], list[str]]:
    log("Wiping transactional data ...")
    tables = wipe()
    # Local upload folders belong to the local dev DB; never delete them when seeding a remote one.
    removed = clear_uploads() if db_info()[0] in LOCAL_HOSTS | {""} else 0
    log(f"  wiped: {', '.join(tables)}; removed {removed} evidence folders")
    online_cases = {case_id for case_id, _ in plan if online or (online_demos and case_id in DEMO_CASES)}
    ages = spread(plan)
    loaded, failures = [], []
    previous_mode = settings.offline_mode
    try:
        # Seed rate embeddings once so the live runs can use vector matching.
        settings.offline_mode = "0" if online_cases else "1"
        run_seed()
        for case_id, target in plan:
            live = case_id in online_cases
            settings.offline_mode = "0" if live else "1"
            try:
                bill_id = load_case(case_id, live)
                move_status(bill_id, target)
                shift_history(bill_id, ages[case_id])
                loaded.append(Loaded(case_id, bill_id))
                log(f"  loaded {case_id}")
            except Exception as exc:  # keep going so one bad case does not hide the others
                failures.append(f"{case_id}: {type(exc).__name__}: {exc}")
                log(f"  FAILED {case_id}: {exc}")
    finally:
        settings.offline_mode = previous_mode
    return loaded, failures


def print_table(loaded: list[Loaded]) -> None:
    rows = []
    for item in loaded:
        row = bill_row(item.bill_id)
        rows.append((item.case_id, row))
    header = ("case", "bill no", "transporter", "status", "verdicts", "lang", "public url")
    body = [
        (c, r["bill_no"], r["transporter"], r["status"], r["verdicts"], r["lang"], r["url"])
        for c, r in rows
    ]
    widths = [max(len(str(x[i])) for x in [header, *body]) for i in range(len(header))]
    for line in [header, *body]:
        print("  ".join(str(v).ljust(w) for v, w in zip(line, widths, strict=True)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reset the dev DB to a clean demo state.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--online", action="store_true", help="use live SIE for every case (costs credits)")
    modes.add_argument("--online-demos", action="store_true",
                       help="use live SIE for demo cases only (costs credits)")
    parser.add_argument("--live", action="append", default=[], metavar="CASE_ID",
                        help="skip this case so it can be sent live in the simulator")
    parser.add_argument("--yes", action="store_true", help="skip confirmations")
    args = parser.parse_args(argv)

    host, database = db_info()
    plan = build_plan(args.live)
    print(f"Database: {database} on {host}")
    print(f"Storage backend: {settings.storage_backend}")
    print("Will wipe: " + ", ".join(WIPED) + " and the stored evidence files "
          f"({'in the database' if settings.storage_backend == 'db' else settings.upload_path}). "
          "Master data is re-seeded from master.json.")
    if host not in LOCAL_HOSTS and not args.yes:
        print(f"Refusing: database host {host!r} is not local. Pass --yes to proceed.")
        return 2
    if host not in LOCAL_HOSTS and settings.storage_backend != "db":
        print(f"Refusing: database host {host!r} is remote but STORAGE_BACKEND is "
              f"{settings.storage_backend!r}; the files would stay on this PC. "
              "Set STORAGE_BACKEND=db.")
        return 2
    online_count = sum(args.online or (args.online_demos and c in DEMO_CASES) for c, _ in plan)
    if online_count:
        print(f"WARNING: {online_count} cases use live SIE and the LLM. This costs credits.")
        if not args.yes and input("Continue? [y/N] ").strip().lower() != "y":
            print("Aborted.")
            return 2
    if not args.live:
        print("Hint: to send one case live during the recording, use --live demo-02-detention-hold")

    loaded, failures = reset(plan, args.online, online_demos=args.online_demos)
    print()
    print_table(loaded)
    print(f"\n{len(loaded)} bills loaded, {len(failures)} failed.")
    for failure in failures:
        print("FAILED " + failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
