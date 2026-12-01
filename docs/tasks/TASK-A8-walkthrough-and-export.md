# Task A8: End-to-end walkthrough of untested flows + payment export

**Agent:** Codex (gpt-6.2-sol). Ownership: `apps/api/**`, `apps/web/**` (follow `design/UI-RULES.md`, pnpm only), new alembic version if needed. No `git add`/`commit`. Never print or edit root `.env`. Read `CLAUDE.md`, `AGENTS.md`, `docs/tasks/CONTRACT.md`, `docs/tasks/TASK-A4-backend-fixes.md` (API spec) first.

Rules: LLM never computes money; every outgoing message passes the guard; money actions need human approval.

## Part 1: Click through the flows nobody has exercised live
Start the stack on spare ports (API **8016**, web **3016**, pointing at the API) with `OFFLINE_MODE=1 INBOUND_QUIET_SECONDS=5`, after `uv run python scripts/demo_reset.py`. Drive the real UI with Playwright (screens into `apps/web/.agent-logs/screens/a8-*.png`) and fix every bug you hit (backend or frontend), with a regression test for each backend fix:
1. **ASK answered by the transporter** (demo-03, `WAITING_ON_TRANSPORTER`): in the simulator, reply from SRR's phone with the LR the question asks about (Hindi, e.g. "LR 458904 है") → bill re-runs, the ASK line resolves to the verdict the rules give, a new summary goes out, bill leaves WAITING. Also a wrong/unknown LR → stays ASK with a clear follow-up question.
2. **Line override (HUMAN tag):** on an AUDITED bill, override one line's verdict/payable with a note → `HUMAN` tag + note shown, totals recomputed by code, override persists after reload and appears in `overrides`.
3. **Release a held message:** force a `needs_review` message (a test hook or a crafted case — don't weaken the guard) → RELEASE ↗ → approver name → message `sent`, `released_by` shown; `blocked` has no release.
4. **Public page upload errors:** `/t/<token>` upload of a disallowed type (415), too large (413), to a bill that's already APPROVED/PAID (409) → friendly bilingual errors on the page; a good POD upload → "received" + re-run.
5. **Approval flow end-to-end in the UI:** submit for approval → approve as named approver → localized approval message sent; double-approve or approve without submit is rejected.

## Part 2: Payment export (completes the state machine)
- `POST /api/bills/export {approver}` → takes all `APPROVED` bills, moves them to `PAID_EXPORTED`, returns a CSV (bill no, transporter, GSTIN, bill date, total billed, total payable, approved by, approved at, line count) and records an export batch (id, by, at, bill ids). `GET /api/exports` lists batches; `GET /api/exports/{id}.csv` re-downloads. Amounts from DB Decimals, never LLM.
- Approvals page: "Export approved (N) ↗" button → confirm dialog with approver name → downloads CSV; exported bills show `PAID_EXPORTED`. Add i18n keys to `en.json` + `hi.json`.
- Tests: export moves only APPROVED bills, is idempotent per bill (no double export), CSV totals match.
- Update `demo_reset.py` only if needed so the reset still works.

## Checks
- `uv run ruff check . && uv run pytest -q` and `pnpm lint && pnpm build` green.
- Finish with `uv run python scripts/demo_reset.py` (offline); stop all servers you started.

## Final report
Per flow: what you did, what broke, the fix, screenshot names. Export API shapes. Files changed, test counts.
