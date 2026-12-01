# Freight audit evaluation

| Metric | offline |
| --- | ---: |
| Cases with output | 50/50 |
| Document classification | 100.0% (129/129) |
| Extraction precision | 100.0% |
| Extraction recall | 100.0% |
| Extraction F1 | 100.0% |
| Rate-line match | 100.0% (62/62) |
| Shipment LR match | 100.0% (62/62) |
| Both match fields | 100.0% (62/62) |
| Verdict | 100.0% (62/62) |
| Ask vs guess | 100.0% (5/5) |
| Exact line payable | 100.0% (62/62) |
| Exact case payable | 100.0% (50/50) |
| Absolute line payable difference (₹) | 0.00 |
| Absolute case payable difference (₹) | 0.00 |
| Reply language | 100.0% (50/50) |
| Guard pass rate | 100.0% (55/55) |
| Median latency (s) | 2.596 |
| Mean latency (s) | 2.798 |

Payable differences include pairs with two numeric values. Exactness also counts null mismatches.

## offline verdict confusion

| Expected / predicted | APPROVE | ASK | DISPUTE | HOLD | REDUCE |
| --- | ---: | ---: | ---: | ---: | ---: |
| APPROVE | 39 | 0 | 0 | 0 | 0 |
| ASK | 0 | 5 | 0 | 0 | 0 |
| DISPUTE | 0 | 0 | 4 | 0 | 0 |
| HOLD | 0 | 0 | 0 | 4 | 0 |
| REDUCE | 0 | 0 | 0 | 0 | 10 |
