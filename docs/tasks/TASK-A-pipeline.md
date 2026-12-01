# Task A: Real audit pipeline (backend)

**Agent:** Codex (gpt-6.2-sol). **Repo:** `D:\personal\apps\freight-audit-agent`. **Supervisor:** Claude (reviews your diff and runs the checks).

Read first: `AGENTS.md`, `docs/architecture.md`, `docs/tasks/CONTRACT.md`, `apps/api/app/schemas/audit.py`, `apps/api/app/schemas/core.py`, `apps/api/app/rules/engine.py`, `apps/api/app/pipeline/`, `apps/api/app/sie/client.py`, `apps/api/app/llm/`.

## You own (only edit these)
- `apps/api/app/**`, **except** `app/schemas/audit.py` (read-only contract)
- `apps/api/alembic/versions/**` (new migrations only; never edit 0001)
- `apps/api/scripts/seed.py`, `apps/api/tests/**`, `apps/api/pyproject.toml`

**Do NOT touch:** `apps/web/**`, `data/**`, `apps/api/eval/**`, `docs/**`, `design/**`, root files. Don't run `git add` or `git commit`. Another agent is writing `data/synthetic/**` and `apps/api/eval/**` at the same time.

## Build
1. **Offline mode switch** (`OFFLINE_MODE` in config) exactly as in CONTRACT §4. Add `rapidfuzz` as a dependency.
2. **Models:** add `code` (unique) + `aliases` (JSON list) to `rate_line`; add `code` to `transporter`; add `drops` to `shipment`; add a `billed_history` table (or reuse bill_line, but the duplicate check must see historical bills). Write Alembic migration `0002`.
3. **seed.py** loads `data/synthetic/master.json` (CONTRACT §2) if it exists (idempotent upsert by code / lr_no), else keeps the current built-in seed. In online mode it also computes rate-line embeddings via SIE `embed` (skip if offline).
4. **Steps** (replace the stubs in `app/pipeline/steps/`); each returns its output plus `engine` and `model`:
   - `ingest`: store files under `UPLOAD_DIR/<bill_id>/`, sha256, `evidence` rows, reject exact duplicate files.
   - `classify`: SIE classify (online) / extension + filename heuristics (offline) → `ClassifiedDoc`; detect lang (`hi` if Devanagari, `mixed` for Hinglish markers, else `en`).
   - `extract`: read (SIE OCR / docling / transcribe online; sidecar text offline), then structured extraction into `ChargeLine` / `ExtractedLR` / `ExtractedPOD` (SIE extract online with LLMClient fallback on validation failure; regex parsers offline). Excel bills: parse with `openpyxl` directly (no model needed). Persist `extracted_field` with EvidenceRef where known.
   - `match`: exact keys first (LR no., normalised truck no.: strip spaces/dashes, uppercase), then semantic: online = SIE embed + pgvector top-k + SIE rerank; offline = rapidfuzz over code + aliases + "from-to vehicle" label. Use `MatchResult.from_candidates` and the fixed bands. A truck number matching ≥2 shipments in the bill period with no LR → MID band with both candidates (this drives the ASK case).
   - `rules`: already real; wire it to matched rate line + shipment + billed_history. Add a toll rule only if needed for ASK (mid/low match ⇒ verdict ASK, payable None).
   - `decide`: LLMClient with `LLM_DECIDE_MODEL` (online) / deterministic template (offline). The LLM receives rule results as facts and returns `LineDecision`; **reject any LLM output whose verdict contradicts a failed rule** and fall back to the rule-derived verdict. Amounts come only from rules.
   - `reply`: build the transporter message(s) in the sender's language (`hi` or `en`): summary always; one `question` per ASK line; LLM (online) or templates (offline, with Hindi templates). Then **guard** every message: code policy (no accusation words, no payment promise unless bill status is APPROVED, verdicts in message match line verdicts, no phone/GSTIN of other parties) + SIE guard online. Failed guard → message not sent, marked in output.
   - `act`: set bill status via `app/state.py` (AUDITED, or WAITING_ON_TRANSPORTER if any ASK), never APPROVED automatically; queue outbound messages through the Channel (simulator or WhatsApp) only after guard passes. Summary messages that mention payable amounts say "sent for approval", not "paid".
5. **Entry point + CLI** exactly as in the docstring of `app/schemas/audit.py`: `app/pipeline/entry.py::audit_documents(...)` and `python -m app.cli audit <case_dir> [--sender]`. The CLI reads `<case_dir>/input/*`, honours `_sidecar` offline, and prints AuditResult JSON (Decimal as string). It must work without a running server (uses the DB from `DATABASE_URL`).
6. **API for the frontend** (keep it small and typed with response models):
   - `GET /api/bills` (list: id, bill_no, transporter, received_via, line_count, total_billed, total_payable, flagged_count, status, created_at)
   - `GET /api/bills/{id}` → AuditResult plus `status`, document URLs and extracted fields with EvidenceRef
   - `GET /api/files/{evidence_id}` serves the stored file
   - `POST /api/bills/{id}/submit-approval`, `POST /api/bills/{id}/approve` (records `approval`, status APPROVED, only then sends the payable confirmation), `PATCH /api/bills/{id}/lines/{line_no}` (human override: verdict + payable + note, audited)
   - `GET /api/simulator/conversations/{phone}` returns both directions so the web simulator can **poll** for agent replies; `POST /api/simulator/messages` returns `{status, wa_message_id, run_id}`.
   - Whatsapp webhook background task and simulator both call the same ingest → pipeline path; a bill groups all files from one sender within a 10-minute window (keep it simple).
7. **Tests** (pytest, offline mode, no network): unit tests for classify heuristics, regex extractors, truck normalisation, matcher bands, decide-guard rejection of contradicting LLM verdicts (use a fake LLMClient), reply guard policy (accusation word → fail; payment promise before APPROVED → fail), state transitions on act. One end-to-end test that builds a tiny case folder in a tmp dir with sidecar text and asserts the AuditResult. Tests must not depend on `data/synthetic` existing.

## Done means
- `cd apps/api && uv sync && uv run ruff check . && uv run pytest -q` all green.
- `docker compose up -d db` (from repo root), `uv run alembic upgrade head`, `uv run python scripts/seed.py` work.
- If `data/synthetic/cases/demo-01-messy-ref` exists by the time you finish, run the CLI on all five demo cases and include the output summary (verdicts per line) in your report; don't fail if it doesn't exist yet.
- Final report: files changed, commands run with results, what's offline-only vs online-wired, anything in the contract you think should change.
