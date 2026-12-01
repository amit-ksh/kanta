# Freight audit evaluation

| Metric | decide-deepseek-s20 | decide-deepseek | decide-gemma-s20 | decide-gliner-decide-s20 | decide-glm-s20 | offline | sie-default-a7 | sie-default-s20 | sie-default | sie-no-rerank-s20 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cases with output | 20/20 | 50/50 | 20/20 | 20/20 | 20/20 | 50/50 | 20/20 | 20/20 | 50/50 | 20/20 |
| Case pass rate | 85.0% (17/20) | 86.0% (43/50) | 90.0% (18/20) | 85.0% (17/20) | 95.0% (19/20) | -- | 95.0% (19/20) | 90.0% (18/20) | 90.0% (45/50) | 90.0% (18/20) |
| Bill number | 100.0% (20/20) | 100.0% (50/50) | 100.0% (20/20) | 100.0% (20/20) | 100.0% (20/20) | -- | 100.0% (20/20) | 100.0% (20/20) | 100.0% (50/50) | 100.0% (20/20) |
| Line LR number | 85.7% (24/28) | 88.1% (59/67) | 88.9% (24/27) | 82.8% (24/29) | 92.3% (24/26) | -- | 92.3% (24/26) | 85.7% (24/28) | 89.4% (59/66) | 85.7% (24/28) |
| Document classification | 100.0% (53/53) | 100.0% (129/129) | 100.0% (53/53) | 100.0% (53/53) | 100.0% (53/53) | 100.0% (129/129) | 100.0% (53/53) | 100.0% (53/53) | 100.0% (129/129) | 100.0% (53/53) |
| Extraction precision | 92.9% | 92.5% | 96.3% | 89.7% | 100.0% | 100.0% | 100.0% | 92.9% | 93.9% | 92.9% |
| Extraction recall | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Extraction F1 | 96.3% | 96.1% | 98.1% | 94.5% | 100.0% | 100.0% | 100.0% | 96.3% | 96.9% | 96.3% |
| Rate-line match | 92.9% (26/28) | 91.0% (61/67) | 96.3% (26/27) | 89.7% (26/29) | 100.0% (26/26) | 100.0% (62/62) | 100.0% (26/26) | 92.9% (26/28) | 92.4% (61/66) | 92.9% (26/28) |
| Shipment LR match | 89.3% (25/28) | 89.6% (60/67) | 92.6% (25/27) | 86.2% (25/29) | 96.2% (25/26) | 100.0% (62/62) | 96.2% (25/26) | 89.3% (25/28) | 90.9% (60/66) | 89.3% (25/28) |
| Both match fields | 89.3% (25/28) | 88.1% (59/67) | 92.6% (25/27) | 86.2% (25/29) | 96.2% (25/26) | 100.0% (62/62) | 96.2% (25/26) | 89.3% (25/28) | 89.4% (59/66) | 89.3% (25/28) |
| Verdict | 92.9% (26/28) | 91.0% (61/67) | 96.3% (26/27) | 89.7% (26/29) | 100.0% (26/26) | 100.0% (62/62) | 100.0% (26/26) | 92.9% (26/28) | 92.4% (61/66) | 92.9% (26/28) |
| Ask vs guess | 100.0% (4/4) | 100.0% (5/5) | 100.0% (4/4) | 100.0% (4/4) | 100.0% (4/4) | 100.0% (5/5) | 100.0% (4/4) | 100.0% (4/4) | 100.0% (5/5) | 100.0% (4/4) |
| Exact line payable | 92.9% (26/28) | 91.0% (61/67) | 96.3% (26/27) | 89.7% (26/29) | 100.0% (26/26) | 100.0% (62/62) | 100.0% (26/26) | 92.9% (26/28) | 92.4% (61/66) | 92.9% (26/28) |
| Exact case payable | 90.0% (18/20) | 90.0% (45/50) | 95.0% (19/20) | 90.0% (18/20) | 100.0% (20/20) | 100.0% (50/50) | 100.0% (20/20) | 95.0% (19/20) | 94.0% (47/50) | 95.0% (19/20) |
| Absolute line payable difference (₹) | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Absolute case payable difference (₹) | 1945.00 | 66870.00 | 35500.00 | 3445.00 | 0.00 | 0.00 | 0.00 | 1575.00 | 29282.50 | 1575.00 |
| Reply language | 100.0% (20/20) | 100.0% (50/50) | 100.0% (20/20) | 100.0% (20/20) | 100.0% (20/20) | 100.0% (50/50) | 100.0% (20/20) | 100.0% (20/20) | 100.0% (50/50) | 100.0% (20/20) |
| Guard pass rate | 91.7% (22/24) | 89.3% (50/56) | 87.5% (21/24) | 83.3% (20/24) | 87.5% (21/24) | 100.0% (55/55) | 91.7% (22/24) | 87.5% (21/24) | 92.9% (52/56) | 91.7% (22/24) |
| Guard sent / needs review / blocked | 22 / 2 / 0 of 24 | 50 / 2 / 4 of 56 | 21 / 2 / 1 of 24 | 20 / 2 / 2 of 24 | 21 / 2 / 1 of 24 | -- | 22 / 2 / 0 of 24 | 21 / 2 / 1 of 24 | 52 / 2 / 2 of 56 | 22 / 2 / 0 of 24 |
| LLM output acceptance (decide + reply) | 46.2% (24/52) | 45.5% (56/123) | 49.0% (25/51) | 41.5% (22/53) | 14.0% (7/50) | -- | 88.0% (44/50) | 40.4% (21/52) | 32.0% (39/122) | 40.4% (21/52) |
| Decision explanation accepted | 0.0% (0/28) | 0.0% (0/67) | 3.7% (1/27) | 13.8% (4/29) | 0.0% (0/26) | -- | 84.6% (22/26) | 0.0% (0/28) | 0.0% (0/66) | 0.0% (0/28) |
| Reply draft accepted | 100.0% (24/24) | 100.0% (56/56) | 100.0% (24/24) | 75.0% (18/24) | 29.2% (7/24) | -- | 91.7% (22/24) | 87.5% (21/24) | 69.6% (39/56) | 87.5% (21/24) |
| SIE errors (failed calls, step errors) | 36 | 94 | 51 | 38 | 64 | -- | 0 | 36 | 95 | 36 |
| Extraction fallbacks | 0 | 0 | 0 | 0 | 0 | -- | 0 | 0 | 0 | 0 |
| Total SIE calls | 268 | 638 | 276 | 278 | 309 | -- | 217 | 268 | 639 | 268 |
| Median latency (s) | 17.157 | 16.503 | 22.329 | 24.738 | 51.829 | 2.596 | 24.399 | 27.852 | 23.441 | 28.134 |
| p95 latency (s) | 25.048 | 25.571 | 131.899 | 39.451 | 63.033 | -- | 35.651 | 39.197 | 38.522 | 39.472 |
| Mean latency (s) | 17.695 | 17.012 | 38.711 | 26.005 | 51.520 | 2.798 | 26.272 | 27.791 | 25.162 | 28.032 |

Payable differences include pairs with two numeric values. Exactness also counts null mismatches.

## decide-deepseek-s20 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |
| SPURIOUS | 2 | 0 | 0 | 0 | 0 |

## decide-deepseek verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 38 | 1 | 0 | 0 | 0 |
| ASK | 0 | 5 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 4 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 4 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 10 |
| SPURIOUS | 5 | 0 | 0 | 0 | 0 |

## decide-gemma-s20 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |
| SPURIOUS | 0 | 0 | 0 | 0 | 1 |

## decide-gliner-decide-s20 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |
| SPURIOUS | 3 | 0 | 0 | 0 | 0 |

## decide-glm-s20 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |

## offline verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 39 | 0 | 0 | 0 | 0 |
| ASK | 0 | 5 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 4 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 4 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 10 |

## sie-default-a7 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |

## sie-default-s20 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |
| SPURIOUS | 2 | 0 | 0 | 0 | 0 |

## sie-default verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 38 | 1 | 0 | 0 | 0 |
| ASK | 0 | 5 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 4 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 4 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 10 |
| SPURIOUS | 4 | 0 | 0 | 0 | 0 |

## sie-no-rerank-s20 verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 12 | 0 | 0 | 0 | 0 |
| ASK | 0 | 4 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 2 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 3 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 5 |
| SPURIOUS | 2 | 0 | 0 | 0 | 0 |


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
