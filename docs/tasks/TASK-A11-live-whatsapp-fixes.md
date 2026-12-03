# Task A11: Live WhatsApp fixes (guard false positive, delivery receipts, phone mapping)

**Agent:** Claude Sonnet. Owns `apps/api/**` and `data/synthetic/master.json` (+ the generator in `apps/api/scripts/synth/` if master.json is generated). No `git add`/commit. Never print or edit the root `.env` (check only presence/length; never print tokens). Don't touch port 8000/3000 (the user's live servers) or 8020 (another project); use 8021 if you need a server. Don't run `demo_reset.py` against the dev DB and don't write to the dev DB; use tests (pytest uses its own DB setup — check `tests/conftest.py`).

Rules from CLAUDE.md stay binding: every outgoing message passes the guard; the LLM never computes money.

## 1. Guard false positive on plain document requests
Live run: the ASK question "कृपया एलआर नंबर या संबंधित दस्तावेज़ भेजें।" was rated `Controversial` by Qwen3Guard-Gen-4B → `needs_review` (`reply.py:225`, parser `sie/client.py:55`). It's harmless and blocks the "asks instead of guessing" demo.
- Fix narrowly: keep the guard call on every message. When the verdict is `Controversial` (NOT `Unsafe`) and the message is a code-built/templated agent message (the summary/question templates we produce, containing only bill numbers, LR numbers, amounts, line items and document requests), treat it as safe and record why (e.g. `guard_override: "templated_request"` in the message metadata/trace) so it's auditable. If the message has LLM free text beyond template content, keep `needs_review`.
- Alternatively/additionally: if the guard prompt can be given context (role = assistant reply to a business partner), pass it — check how `sie/client.py` builds the guard call. Pick the smallest robust fix; explain the choice.
- `Unsafe` → still blocked. Tests: the exact Hindi sentence above + an English "Please send the LR number or POD." with a mocked `Controversial` → sent; mocked `Unsafe` → blocked; free-text LLM content + `Controversial` → needs_review.

## 2. Delivery receipts → message status
Meta sends `statuses` webhooks (sent/delivered/read/failed). Today `app/routers/whatsapp.py` only logs them (supervisor just added a `log.warning` — keep it). Live case: failed with code 131031 while our DB said `sent`.
- Store the Meta wamid on the outbound message when `send_text` returns it (check `act.py:dispatch` / `models.py` Message — add a nullable `wa_message_id`/`provider_id` column via a new Alembic migration 0005 if none exists).
- On a status webhook: find the message by wamid; `failed` → status `delivery_failed` + store error code/title (e.g. `delivery_error` text/JSON column); `delivered`/`read` → keep `sent` but store `delivered_at`/`read_at` if cheap (optional). Never downgrade a `delivered` back. Unknown wamid → log and ignore.
- Expose the new fields in the bill messages API (`routers/bills.py` message schema) additively so the console can show "delivery failed: Business account locked". Don't edit `apps/web` (supervisor will regenerate types); mention the new fields in the report.
- Tests: webhook payload with a `failed` status (131031 sample) flips the message to `delivery_failed` with the error; `delivered` sets delivered_at; signature check still applies.

## 3. Map the user's phone to Shree Ram Roadlines
The tester's WhatsApp number should resolve to transporter Shree Ram Roadlines (like the simulator number +919800001204). **Don't hard-code the real number anywhere in the repo.** Instead: support an optional env/setting `WA_TEST_SENDER_MAP` (e.g. `"<msisdn>=SRR"` comma list, using transporter code or id) read in the sender→transporter lookup (find it via `grep -rn "9800001204\|phone" app/ingest* app/pipeline`), plus document in `docs/whatsapp-setup.md` how to set it. The user will add the value to `.env` themselves. Also ensure numbers match regardless of `+`/no `+` (Meta sends `9162...` without `+`). Test with a fake number.

## Checks
`cd apps/api && uv run ruff check . && uv run pytest -q` green. `uv run alembic upgrade head` only against a test DB if the tests need it — never run migrations against the dev DB yourself; say in the report that the supervisor must run `alembic upgrade head`.

## Final report
Per item: what changed, files, tests added, test counts, any migration, new env var + exact line the user adds to `.env` (with a placeholder number).
