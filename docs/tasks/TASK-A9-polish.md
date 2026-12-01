# Task A9: Pre-demo polish

**Agent:** Codex (gpt-6.2-sol). Ownership: `apps/api/**`, `apps/web/**`. No `git add`/`commit`. Never print or edit root `.env`. pnpm only; `design/UI-RULES.md` binding. Rules: money from the rules engine/DB only; guard on every outgoing message.

## Supervisor findings from C3 screenshots and earlier reviews
1. **Savings is overstated.** Dashboard and transporter pages count HOLD lines (e.g. demo-02 ₹6,000 held) as savings. Held money isn't saved — it's pending. Define: **savings = billed − payable on REDUCE + DISPUTE lines** (and human overrides that reduce); show **held** (HOLD) and **awaiting info** (ASK) as separate amounts ("₹6,000 held"). Update `/api/dashboard`, `/api/transporters*`, approvals KPIs, savings-by-rule, tests.
2. **Offline numbers look fake on camera:** "Median audit time 0.1 s" and "0 SIE calls" come from offline seeding. Add `demo_reset.py --online-demos`: background cases offline (free), the 5 demo cases through live SIE (~60 calls) so their traces, latency and SIE counts are real. On the dashboard, compute median time and SIE calls only from runs that used SIE; if none, show "—" with a muted "offline data" note instead of 0.1 s / 0. Don't run `--online-demos` yourself; test the code path with mocks.
3. **Landing "SIE models used" is out of date after A7:** LLM table extraction (Qwen3.8-27B) is primary and GLiNER2 is the fallback; translation is not a separate call now (check `reply.py`/config and show what's really used). Generate the model list from config (or one shared constant) so it can't drift. Reword "A7 subset cases passed" → "after quality fixes (20-case set)"; keep numbers from `eval-proof.json`.
4. **Dashboard 360 px:** the "By transporter" table clips its last column. Make it a card list or a horizontal-scroll container with visible affordance; no page-level horizontal scroll. Check every C3 page at 360 px for clipping.
5. **Voice highlight:** when Whisper returns one segment for the whole note, selecting a line highlights the whole transcript. Use word timestamps to highlight only the words that support the line (match the line's amount/LR/time tokens to words; fall back to the segment).
6. **Public page EN toggle** doesn't translate the line reasons (they're only in `reply_lang`). Store/return reasons in both languages (`reason`, `reason_en`, `reason_hi` — template-built, no LLM needed) and switch with the toggle.
7. **Dev dependencies for data regeneration:** add `gtts` and `reportlab` to a uv dev/optional group so `gen_synthetic.py` runs without `--with`.

## Checks
- `uv run ruff check . && uv run pytest -q`, `pnpm lint && pnpm build` green.
- Spare ports API 8018 / web 3018 after `uv run python scripts/demo_reset.py` (offline): Playwright screenshots `apps/web/.agent-logs/screens/a9-*.png` of dashboard (desktop + 360), transporter detail, audit voice tab (demo-02, line selected), public page EN + HI, landing models section. Stop servers; finish with the offline reset.

## Final report
Per item: fix + evidence; files changed; test counts.

---
## SPLIT (supervisor, after start): backend = Codex (A9-API), frontend = Sonnet (A9-WEB). Run in parallel.

### API contract both sides code against (additive)
- `GET /api/dashboard`: `savings` = REDUCE + DISPUTE (+ reducing overrides) only; add `held: str` (HOLD billed − payable), `awaiting_info: str` (ASK billed), `savings_by_rule` excludes HOLD/ASK; `median_audit_seconds: float|null` and `sie_calls: int|null` computed only from runs that used SIE (null when none); add `online_runs: int`.
- `GET /api/transporters` rows and `GET /api/transporters/{id}`: same `savings` definition; add `held`, `awaiting_info`.
- `GET /api/bills` items: add `savings`, `held` (strings) so approvals KPIs use them.
- `GET /api/public/bills/{token}` lines: add `reason_en`, `reason_hi` (template-built, no LLM); keep `reason` (= reply_lang).
- `GET /api/meta/models` → `[{capability, model, role: "primary"|"fallback", used: bool}]` built from settings + the real call paths (A7: LLM table extraction primary, GLiNER2 fallback; no separate translate call unless config enables it).
- Regenerate nothing in web from the API side; web runs `pnpm gen:api` once the API has the fields (or hand-types with `// TODO regenerate`).

### A9-API (Codex) owns `apps/api/**` only: items 1 (backend), 2 (`--online-demos` + metrics), 3 (`/api/meta/models`), 6 (backend), 7. Partial edits from the first attempt exist in `app/routers/reporting.py`, `app/routers/transporters.py`, `app/schemas/reporting.py`, `app/report_amounts.py` — review and keep or redo. Tests for each. ruff + pytest green. No screenshots needed.

### A9-WEB (Sonnet) owns `apps/web/**` only: items 1 (show savings / held / awaiting info separately on dashboard, transporter pages, approvals KPIs), 2 (show "—" + muted "offline data" when metrics are null), 3 (landing models section from `/api/meta/models` with a static fallback; reword "A7 subset" → "after quality fixes (20-case set)"), 4 (360 px: dashboard "By transporter" + transporter detail recent-bills table 650px wide — card list or scroll container with affordance; check all pages), 5 (voice word-level highlight), 6 (public page EN/HI toggle switches `reason_en`/`reason_hi`, falls back to `reason`). Everything degrades gracefully if a field is missing. Fix the EN language button locator issue on the public page if it's a real a11y bug. `pnpm lint && pnpm build` green; Playwright screenshots `apps/web/.agent-logs/screens/a9-*.png` once the API side is live (API 8018 / web 3018), else with fallbacks and say so.
