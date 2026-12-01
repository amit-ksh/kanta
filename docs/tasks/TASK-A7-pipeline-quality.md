# Task A7: Pipeline quality fixes from the online eval

**Agent:** Codex (gpt-6.2-sol). Ownership: `apps/api/app/**`, `apps/api/tests/**`, `apps/api/eval/**` (results only). Don't touch `apps/web/**`, `data/synthetic/**`, `app/schemas/audit.py` field meanings. No `git add`/`commit`. Never print or edit root `.env`. Read `CLAUDE.md`, `AGENTS.md`, `docs/tasks/CONTRACT.md`, the "Online eval (2026-12-01)" section of `docs/tasks/SIE-FINDINGS.md` and `apps/api/eval/results/REPORT.md` first.

Rules that still hold: the LLM never computes money; every outgoing message passes the guard (fail-closed); LLM access only via LLMClient.

## Fix (each with an offline unit test using the real failing text where possible)
1. **Phantom bill lines** (case-003-duplicate, case-032-duplicate: a 1-line bill came back with 2 extra APPROVE lines from LLM table extraction). Add a deterministic post-check in extract: every extracted line must be grounded in the document text (its amount appears in the OCR/docling text, and its LR or description token appears near it); drop ungrounded lines and record the drop in the step's `calls`/notes. If the bill states a total, the kept lines must sum to it; if they don't, prefer the subset that does, otherwise keep grounded lines and flag. Look at the stored run_step outputs / eval result json for those cases to see exactly what the LLM returned.
2. **Decision explanations are rejected 66/66** by the fact validator, so the LLM decide call is pure waste. Find why (look at rejected outputs in run_step calls): validator too strict (e.g. ₹ formatting `6,000` vs `6000.00`, Hindi digits, dates, LR with/without prefix, hours) or prompt bad. Fix the normalisation and the prompt so correct explanations pass while numbers/ids not in the facts still reject (keep negative tests). Target: most explanations accepted on the subset. If it can't reach that, make decide skip the LLM call when `DECIDE_ENGINE=template` and recommend it.
3. **GLiNER2 `sie:extract` returns HTTP 500 on 94/125 calls.** Reproduce with one call (log request shape, no secrets), find the cause (schema size, text length, unsupported field, Devanagari, etc.) and fix the request (e.g. truncate/chunk text, smaller schema). If it's server-side and unfixable, skip the GLiNER2 call when the LLM table extraction already succeeded (save latency) and keep it as a fallback only. Record the finding.
4. **Guard blocked 2 messages** (case-011-extra-drop, case-026-ambiguous-truck) and ~30% of reply drafts were rejected. Find the reasons from stored `guard_reasons` / call outputs. Fix false positives (allowlist gaps, policy words) without weakening real blocks; tests for both.
5. **case-024-messy-ref** ASK instead of APPROVE (match 0.70, mid band, no rate line). Look at why the rate line wasn't found; fix only if it's a real matching bug (don't lower thresholds blindly).
6. Remove the pointless `translate("Hello")` call made on every reply (find it in reply step).

## Checks
- `uv run ruff check . && uv run pytest -q` green.
- **Online re-check (approved, bounded):** run the baseline candidate on the 20-case subset only: from `apps/api`, `uv run python eval/run_candidates.py --only sie-default --cases-file eval/subset-20.txt --suffix -a7` (check the flags in run_candidates.py). Compare with `sie-default-s20`: pass rate, verdict, case payable, guard pass, decision/reply acceptance, SIE errors, latency. Then confirm the 5 demo cases pass. Don't run the full 50 or other candidates.
- Then `uv run python scripts/demo_reset.py` (offline) to restore the demo DB.

## Final report
Root cause + fix for each item, files changed, test counts, before/after table on the subset, anything left.
