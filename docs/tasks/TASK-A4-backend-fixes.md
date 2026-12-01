# Task A4: Backend fixes and API additions

**Agent:** Codex (gpt-6.2-sol). Ownership: `apps/api/app/**`, new alembic versions, `apps/api/tests/**`, `apps/api/scripts/seed.py`. **Task C2 is editing `apps/web/**` at the same time and codes against the API spec below: implement it exactly** (names, shapes). Additive only; don't break existing fields. No `git add`/`commit`. Never print or edit root `.env` (you may add new keys to `.env.example`).

## Fix
1. **PII guard false positive (blocker).** `superlinked/pii-redact` flags the invoice number `SRR/2611/0457` as a bank account, so every summary is blocked. Build an **allowlist per message** of identifiers that are legitimately in it: bill no., LR nos., truck nos., rate codes, the recipient transporter's own phone/GSTIN, our own company name/GSTIN, amounts, dates. Normalise (strip `/ - space`, case) and drop PII hits whose text matches an allowlisted value. Anything else still blocks (fail-closed stays). Unit tests: invoice no. passes; another transporter's phone/GSTIN still blocks.
2. **Qwen3Guard `Controversial`** → message status `needs_review` (not sent; shown in the UI with a release action). `Unsafe` → `blocked`. Add `POST /api/messages/{id}/release {approver}`: only for `needs_review`, records who released it, then sends through the channel. `blocked` can't be released.
3. **Debounce inbound bursts.** Buffer inbound messages per sender; run the pipeline once after `INBOUND_QUIET_SECONDS` (default 15) of no new messages from that sender, grouping text + files into one bill. Same path for WhatsApp webhook and simulator. Simulator `POST` returns `{status:"queued", wa_message_id, bill_id, run_id|null, runs_after_seconds}`.
4. **Reply language = the sender's own language in this bill** (latest text or voice note: `hi` if Devanagari or Hindi transcript, Hinglish→`hi`, otherwise `en`); fall back to the transporter's `preferred_lang` only when there's no text or voice.
5. **Stable conversation order.** Add a monotonic `seq` to `message` (migration) and order by it; return it.
6. **ASK questions name the candidates** when there are any: e.g. Hindi "मद 1 (वापसी टोल ₹1,000): गाड़ी MH12AB1234 के इस हफ़्ते दो ट्रिप हैं: LR 458821 या LR 458904? कृपया सही LR बताएं।" English equivalent. Numbers/ids still validated against facts.

## API additions (exact)
- `GET /api/bills` items add: `verdict_counts: {APPROVE:int, REDUCE:int, DISPUTE:int, HOLD:int, ASK:int}`, `open_questions: int`, `reply_lang: "en"|"hi"`.
- `GET /api/bills/{id}` adds:
  - `overrides: [{line_no, verdict, payable_amount (string|null), note, by, at}]`
  - `transcripts: [{evidence_id, lang, text, segments: [{t_start, t_end, text}], words: [{t_start, t_end, text}]}]`
  - `messages: [{id, seq, kind, lang, body, status: "draft"|"needs_review"|"blocked"|"sent"|"delivery_failed", guard_reasons: [str], released_by: str|null, created_at}]`
  - `public_url: str` = `${PUBLIC_WEB_URL}/t/{token}`
- `GET /api/transporters` → `[{id, code, name, phone, preferred_lang}]`.
- `GET /api/simulator/conversations/{phone}` items include `seq`, `direction`, `body`, `lang`, `status`, `bill_id`, `created_at`, `attachment: {name, mime, url}|null`.
- **Public transporter view** (no login): token = HMAC-SHA256(bill_id, `PUBLIC_LINK_SECRET`) url-safe, encoded with the bill id (e.g. `<bill_id>.<sig>`); reject bad signatures with 404.
  - `GET /api/public/bills/{token}` → `{bill_no, transporter_name, status, reply_lang, total_billed, total_payable, open_questions, lines: [{line_no, charge_type, description, billed_amount, payable_amount, verdict, reason}]}` (reason = transporter-facing explanation in `reply_lang`; **no** internal notes, rule ids, match scores or other parties' data).
  - `POST /api/public/bills/{token}/files` (multipart) → stores the file as new evidence on that bill and re-runs the pipeline for it; returns `{status:"queued", run_id|null}`.
  - The summary message ends with the public link line (in the reply language). The link must pass the PII allowlist.
- `POST /api/messages/{id}/release` as above.

## Tests (offline) and checks
- Unit tests for every fix; an API flow test (TestClient): simulator text + file inside the quiet window → one bill; override a line → appears in `overrides`; submit-approval → approve → payable confirmation message `sent` via simulator channel only after approve; public token good/bad; release only from `needs_review`.
- `uv run ruff check . && uv run pytest -q` green; `alembic upgrade head` works on the dev DB.
- Online: run `demo-01` and `demo-03` with `OFFLINE_MODE=0`; report message statuses (summary must now be `sent`/sendable; demo-03 question text).
- Final report: files changed, commands with results, the exact API shapes as implemented (paste the Pydantic models), anything you couldn't do.
