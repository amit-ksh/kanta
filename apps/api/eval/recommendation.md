## Recommendation (online eval, 2026-12-01)

Columns ending `-s20` ran the fixed 20-case stratified subset (`subset-20.txt`); `sie-default-s20` is the
baseline restricted to those 20 cases. `sie-default` and `decide-deepseek` ran all 50. Online runs use
`workers=3`, so latencies include some contention. `LLM_FALLBACK_MODEL` was cleared for every run.

**Keep `Qwen/Qwen3.8-27B-FP8` for the whole chat role** (`SIE_CHAT_MODEL`, `SIE_EXTRACT_LLM_MODEL`,
`LLM_DECIDE_MODEL=sie:Qwen/Qwen3.8-27B-FP8`, `LLM_REPLY_MODEL=sie:Qwen/Qwen3.8-27B-FP8`), keep `MATCH_RERANK=1`
and `DECIDE_ENGINE=llm`. No candidate beat it on the criteria.

- DeepSeek-V4.1-Flash: fastest (median 16.5 s vs 23.4 s) and 100% reply acceptance, but the 50-case confirmation
  lost: 43/50 cases pass vs 45/50, case-total payable 45/50 vs 47/50, 4 blocked messages vs 2. It invents extra
  bill lines (case-004: total payable overstated by INR 37,275). Not safe for money.
- GLM-5.3-Flash: best subset accuracy (19/20, verdict 100%) but median 51.8 s, only 29% of reply drafts accepted
  and 309 SIE calls (vs 268). Too slow for a live demo.
- gemma-4-31B: 18/20, verdict 96%, but p95 latency 132 s (cold start) and 51 errors.
- gliner-decide: worse verdict accuracy (89.7% vs 92.9% on the subset), 2 blocked messages.
- no-rerank: identical results to default on this corpus; rerank adds no measurable accuracy here.
- translate-hymt: dropped (out of capacity). guard-qwen3guard: already the default guard, so not re-run.
