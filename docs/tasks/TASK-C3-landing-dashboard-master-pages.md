# Task C3: Landing page, dashboard, contracts and transporters pages

**Agent:** Codex (gpt-6.2-sol). Ownership: `apps/web/**`, `apps/api/app/routers/**` + `apps/api/app/schemas/**` (additive read-only endpoints), `apps/api/tests/**`. No `git add`/`commit`. Never print or edit root `.env`. pnpm only. **`design/UI-RULES.md` and `design/theme.css` are binding** (radius 0, ink/steel/signal-orange, Barlow Condensed headings, JetBrains Mono for numbers/ids, verdict colours). Read `design/design-system.html`, `docs/research/03-freight-bill-audit-market.md`, `docs/research/04-demo-script-notes.md`, `README.md`, `docs/architecture.md` first.

Rules: every number shown comes from the DB/rules engine (Decimal), never invented; Hindi + English (`en.json`/`hi.json` complete); works at 360 px.

## API (read-only, additive; regenerate `api-types.ts` with `pnpm gen:api`)
- `GET /api/dashboard?days=30` → `{period_days, bills_audited, lines_audited, total_billed, total_payable, savings (billed − payable on decided lines), savings_by_rule: [{rule_id, label, amount, lines}], verdict_counts, by_transporter: [{transporter_id, name, bills, billed, payable, savings, dispute_rate}], open: {ask, hold, dispute, needs_review_messages, pending_approval}, median_audit_seconds, sie_calls, auto_decided_share, daily: [{date, bills, billed, savings}]}`. Amounts as strings.
- `GET /api/contracts` → contracts with rate lines `[{code, transporter, lane_from, lane_to, vehicle_type, base_rate, free_hours, detention_per_day, free_drops, extra_drop_rate, aliases, valid_from, valid_to, lines_billed, last_billed_at}]`.
- `GET /api/transporters/{id}` → transporter + stats `{bills, billed, payable, savings, verdict_counts, avg_reply_hours?, recent_bills[], rate_lines[], preferred_lang, phone, gstin}`. Keep the existing list endpoint; add per-row `bills`, `open_issues`, `savings` (additive).
- Tests for each endpoint (sums match the bills in the DB).

## Pages
1. **Landing `/`** — product pitch for judges in the industrial style: hero ("Freight bills audited on WhatsApp, in Hindi and English"), the problem (logistics ≈ 7.97% of GDP, overbilling stats from the research doc with sources), how it works (WhatsApp → extract → match contract → rules → reply → human approval; the 8 steps), **the SIE models used** (each capability → model), live proof numbers from the online eval (45/50 baseline, A7 subset 19/20, 100% payable on subset — read from a small static JSON generated from `apps/api/eval/results/*.json`, don't hardcode prose numbers), CTAs "Open console ↗" and "Try the simulator ↗". Bilingual toggle. Fast (server component, no console JS).
2. **Dashboard `/dashboard`** (add to console nav, make it the console home after login/landing): KPI tiles (bills audited, billed, payable, **savings**, auto-decided share, median audit time), savings by rule bar chart, verdict mix, daily trend, transporter table (sortable: savings, dispute rate), "needs attention" list (ASK/HOLD/DISPUTE/needs_review/pending approval) linking to audits. Period switch 7/30/90 days. Use the existing KpiTile/VerdictChip/Money components; charts minimal and on-theme (use a small lib already in the repo or plain SVG — no heavy deps).
3. **Contracts `/contracts`**: table of rate lines grouped by transporter/contract; filters (transporter, lane, vehicle); a detail drawer showing all terms (free hours, detention/day, free drops, extra-drop rate, aliases, validity) and usage (lines billed, last billed, recent audits that cited it). Read-only.
4. **Transporters `/transporters`** list (name, code, phone, language chip HI/EN, bills, open issues, savings) → **`/transporters/[id]`** detail: KPIs, verdict mix, recent bills (link to audit), their rate lines, simulator conversation link.

## Checks
- `uv run ruff check . && uv run pytest -q`, `pnpm lint && pnpm build` green.
- Run on spare ports (API 8017, web 3017) after `uv run python scripts/demo_reset.py` (offline). Playwright screenshots desktop + 360 px into `apps/web/.agent-logs/screens/c3-*.png` for `/`, `/dashboard`, `/contracts`, `/transporters`, `/transporters/<id>`, both languages for `/`. Stop servers after.

## Final report
Files changed, API shapes, screenshots list, test counts, anything faked/placeholder (should be none).
