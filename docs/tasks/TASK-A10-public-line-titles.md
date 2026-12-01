# Task A10: Clean line titles on the transporter page

The public page `/t/<token>` shows the raw OCR description as the line title, e.g.
"Detention | LR No: 458821 | Truck: MH12AB1234 | From: Pune | To: Nashik | Vehicle Type: 32ft | INR 6,000.00".
It must read like "Detention · LR 458821" (Hindi: "रुकने का शुल्क (डिटेंशन) · LR 458821").

## API (Codex, `apps/api/**` only)
`GET /api/public/bills/{token}` lines add: `lr_no: str|null` (the line's own LR — the transporter's own data, OK to show), `truck_no: str|null` if available, `title_en`, `title_hi` (code-built: localized charge-type label + " · LR <lr>"; no LLM; no rate codes, scores or other parties' data). Keep `description` for backward compatibility. Same `title_en/title_hi` on bill detail lines is welcome (additive). Tests. ruff + pytest green.

## Web (Sonnet, `apps/web/**` only)
Public page uses `title_en`/`title_hi` per the EN/HI toggle, falling back to a localized charge-type label + LR, never the raw description. Check the console audit view line titles too: if they show the raw OCR string, use a clean label there as well (keep the raw text available in the evidence panel). Degrade gracefully if fields are missing. `pnpm lint && pnpm build` green; regenerate types once the API is ready (API_URL=http://localhost:8019 pnpm gen:api).

## Both
No git add/commit. Never print/edit root `.env`. **Do NOT run `scripts/demo_reset.py` and do not write to the dev Postgres DB** — the supervisor is loading live demo data into it. Use SQLite / test fixtures, and spare ports 8019 (API) / 3019 (web) only.
