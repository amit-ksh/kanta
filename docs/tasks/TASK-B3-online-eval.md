# Task B3: Online accuracy test and model choice

**Agent:** Claude Sonnet subagent. Ownership: `apps/api/eval/**`, `docs/tasks/SIE-FINDINGS.md` (append a section). Code changes in `apps/api/app/**` only if a candidate can't be selected by env var (keep them tiny, tests green). No `git add`/`commit`. Never print or edit root `.env`. **The user approved spending SIE credits for this task — but keep it bounded as below.**

## Goal
Real (not circular) accuracy numbers for the pitch, and the cheapest model setup that passes. The offline 100% is circular (sidecars come from ground truth); online runs use real docling/OCR/Whisper/GLiNER2/LLM.

## Plan (stop and report if something is badly broken instead of burning credits)
1. **Smoke:** run the 5 demo cases online with the current defaults (`eval/candidates.toml` → `sie-default`). Fix harness problems first.
2. **Baseline:** all 50 cases, `sie-default`. Results to `eval/results/sie-default.json`.
3. **Make the comparison meaningful.** Verdicts come from the rules engine, so a model mostly affects: extraction (bill tables via `SIE_CHAT_MODEL`), fact-checked explanations (accepted vs rejected by the validator), reply quality/language, latency, and errors. Make sure `report.py` shows per run: case pass rate, line-verdict accuracy, payable-amount exact match, field extraction accuracy (bill no, LR, truck, amounts), shipment/rate match accuracy, ASK precision, reply_lang correct, guard pass rate (sent vs needs_review/blocked), LLM output acceptance rate (validator), SIE error/fallback count, median + p95 case latency, total SIE calls. Add what's missing (from run_step data / AuditResult).
4. **Candidates — on a fixed stratified subset of 20 cases** (all 5 demos + 15 covering every scenario type and both languages; write the list to `eval/subset-20.txt`). Swap the **whole chat role together** (`SIE_CHAT_MODEL`, `LLM_DECIDE_MODEL`, `LLM_REPLY_MODEL`) per candidate: Qwen3.8-27B-FP8 (baseline), DeepSeek-V4.1-Flash, gemma-4-31B, GLM-5.3-Flash (use the exact ids in candidates.toml). Also `sie-no-rerank` and `decide-gliner-decide`. Drop `translate-hymt` (out of capacity). If a model id errors on first call, record it and skip.
5. **Pick:** cheapest/fastest setup that matches baseline on verdicts + payable + extraction and has ≥ baseline guard pass and LLM acceptance. If a cheaper one wins on the subset, re-run it on all 50 to confirm. Don't change `.env`; recommend the env values in the report.
6. **Error analysis:** for every failed case in the baseline, one line: case, what differed (field/match/verdict/lang), root cause (OCR, extraction, matching, rules, lang), and whether it's a demo case. Flag anything that would break a demo case live.

## Output
- `eval/results/REPORT.md` regenerated with a comparison table + the recommendation.
- Append "Online eval (date)" to `docs/tasks/SIE-FINDINGS.md`: headline numbers, recommended models, failure list.
- Use `OFFLINE_MODE=0` explicitly; `PYTHONIOENCODING=utf-8` for Hindi output (no `python -I`).
- Eval writes audits into the dev DB — that's fine; at the end run `uv run python scripts/demo_reset.py` (offline) to restore the demo state.

## Final report
Headline numbers (baseline 50), comparison table, recommendation with reasons, failure list, total SIE calls made, any harness changes, `ruff`/`pytest` results if code changed.
