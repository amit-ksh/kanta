# Task A5: Reply-language bug and approval message

**Agent:** Claude Sonnet subagent. Ownership: `apps/api/app/**`, `apps/api/tests/**`. Task C2 is editing `apps/web/**` at the same time: don't touch it. Additive API changes only. No `git add`/`commit`. Never print or edit root `.env`.

## Supervisor live findings (API on :8013, `OFFLINE_MODE=0`, simulator)
1. **Reply language wrong.** Sent the demo-01 bill PDF, then a Hindi text `नमस्ते, बिल और एलआर भेज दिया है` (posted with Python httpx, proper UTF-8) from `+919800001204`. `reply_lang` came back `en`, and the summary was English.
   - The message was grouped into an **already-AUDITED bill** from a test a few minutes earlier (the `GROUPING_WINDOW` + `GROUPABLE` statuses in `app/ingest.py::persist_inbound`). That bill's existing chat evidence was garbled `??????` (from a Git Bash curl test, so that part is a test artefact). But the new correct Hindi chat **does not appear as a second `chat_text` evidence row** on that bill (only the old one is listed), and `reply_language()` used the old one.
   - The supervisor already changed `app/pipeline/steps/extract.py` so text documents take their language from the script (`language(text)`), and only voice notes use the reader's declared language. Keep that.
   - Find out why the second chat text didn't become evidence or wasn't used, and fix it. `source_langs` order must follow **message arrival order** (`message.seq` / evidence created order), not classification order, so "latest text or voice decides" is true.
2. **Grouping rules:** a new inbound message should join an existing bill only if that bill is still `DRAFT` or `WAITING_ON_TRANSPORTER` (an answer to an ASK question), or the bill's pending run hasn't started yet. A message to an `AUDITED`/`PENDING_APPROVAL`/`APPROVED` bill starts a **new** bill, unless it carries a file and no new bill would make sense. Keep it simple and document the rule in the code. Make sure a reply to an ASK question re-runs the bill and can resolve the ASK (e.g. "LR 458904 hai" → the toll line matches LR 458904).
3. **Approval confirmation message** is English and awkward: `Payment of INR 0.00 for your freight bill is approved.` Make it: reply language; includes bill no.; uses ₹ formatting like the summary; for a ₹0 payable say the bill was reviewed and nothing is payable for the listed lines (no "payment approved"); passes the guard; stays the only message allowed to say "approved".

## Tests (offline, real UTF-8 Hindi strings)
- PDF then Hindi text in one burst → `reply_lang == "hi"`; English text → `en`; Hindi voice (offline sidecar) then English text → `en` (latest wins).
- Message to an AUDITED bill creates a new bill; message to a WAITING_ON_TRANSPORTER bill joins it and re-runs; an ASK answered with an LR resolves to APPROVE/REDUCE as the rules say.
- Approval message in hi/en, ₹0 and non-zero variants.
- `uv run ruff check . && uv run pytest -q` green.

## Done means
- Tests above green. Then live: run the API on port **8014** with `OFFLINE_MODE=0 INBOUND_QUIET_SECONDS=5`; post (with Python httpx, not curl) demo-01 `bill.pdf` + the Hindi text above from a **new** test phone not used before (e.g. `+919800009999`, add it as a transporter if required, or use SRR's number after confirming no recent bill exists), confirm `reply_lang == "hi"` and the Hindi summary; submit-approval + approve → Hindi approval message. Paste the message texts (UTF-8: run Python with `PYTHONIOENCODING=utf-8`, without `-I`). Stop the server after.
- Final report: root cause of the missing evidence, files changed, test counts, live outputs.
