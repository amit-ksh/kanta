# Task A6: Demo reset and seed script

**Agent:** Claude Sonnet subagent. Ownership: `apps/api/scripts/demo_reset.py` (new), `apps/api/scripts/seed.py`, `apps/api/app/**` (only small helpers you need), `apps/api/tests/**`, `README.md` (one "Demo reset" section). Don't touch `apps/web/**`. No `git add`/`commit`. Never print or edit root `.env`.

## Why
The dev inbox has ~15 copies of `SRR/2611/0457` from test runs. Before recording the demo we need one command that gives a clean, realistic console.

## Do
`uv run python scripts/demo_reset.py [--online] [--live CASE_ID ...] [--yes]`

1. **Safety:** refuse unless the DB host is `localhost`/`127.0.0.1`/`db` or `--yes` is given; print what will be wiped and the DB name (never the password).
2. **Wipe transactional data only:** bills, lines, evidence, messages, runs/run_steps, overrides, approvals, processed-message ids, anything else that isn't master data (find the tables in `app/models.py`). Also clear the stored evidence files directory. Then re-run `seed.py` so master data (transporters, rates, shipments) is fresh. Use one transaction / `TRUNCATE ... RESTART IDENTITY CASCADE` where possible. Must be idempotent (run twice → same result).
3. **Load bills through the real path:** for each chosen case in `data/synthetic/cases/`, send its files (+ chat text / voice note) as **simulator** inbound messages from the transporter's phone, using the same functions the simulator router uses (`persist_inbound` + the pipeline), and run synchronously (don't wait for the debounce timer). Result: conversations, agent replies, guard statuses, public links and traces all exist exactly as if sent live. No WhatsApp sends.
4. **Mix:** the 5 demo cases plus ~10 background cases chosen for variety (different transporters, verdicts, Hindi/English). Then move some through the state machine using the real service functions: ~4 `APPROVED` (approver "Priya (Finance)"), ~3 `PENDING_APPROVAL`, rest left `AUDITED`/`WAITING_ON_TRANSPORTER`. Spread `created_at` of bills/messages/runs over the last ~10 days (newest = demo cases) so the inbox looks like real history.
5. **`--live CASE_ID`** (repeatable): skip that case so the presenter can send it live in the simulator during the video (default: none skipped; print a hint suggesting `--live demo-02-detention-hold`).
6. **Mode:** default forces `OFFLINE_MODE=1` (free, fast). `--online` uses live SIE (costs credits — print a warning with the number of cases and require `--yes` or an interactive `y`). Don't run online yourself.
7. **Output:** a short table: bill no, transporter, status, verdicts, reply_lang, public URL. Exit non-zero if any case fails.

## Also verify (no code unless broken)
- Restart recovery: `ingest.recover()` runs at startup. Write a test: a stored `received` inbound message with no run → after `recover()` + quiet time, the bill gets audited.

## Tests / checks
- A pytest for the reset logic (wipe + idempotent seed + one case loaded) using the test DB setup the existing tests use.
- `uv run ruff check . && uv run pytest -q` green.
- Run it for real on the dev DB (offline): then `GET /api/bills` on a spare port (8015) returns ~15 bills, no duplicates of `SRR/2611/0457`, statuses mixed. Run it a second time → same counts. Stop the server after.

## Final report
Files changed, tables wiped, the cases chosen and why, the output table, test counts.
