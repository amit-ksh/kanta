# Shared contracts (owned by the supervisor)

Several agents work in parallel. These interfaces are fixed so they can't drift apart. If you need a change, write it in your final report, don't just change it.

## 1. AuditResult: `apps/api/app/schemas/audit.py`
The pipeline output, the eval ground truth (`expected.json`) and the frontend's bill view all use this shape. Read the file; it is the spec.

## 2. Master data: `data/synthetic/master.json`
Written by the data generator (Task B). Read by `apps/api/scripts/seed.py` (Task A), which loads it into Postgres when present (falling back to its built-in seed otherwise).

```json
{
  "transporters": [
    {"code": "SRR", "name": "Shree Ram Roadlines", "gstin": "27ABCDE1234F1Z5", "phone": "+919800001204", "preferred_lang": "hi"}
  ],
  "rate_lines": [
    {"code": "RATE-PNQ-NSK-32FT", "transporter_code": "SRR", "lane_from": "Pune", "lane_to": "Nashik",
     "vehicle_type": "32ft", "base_rate": "18400.00", "free_hours": 24, "detention_per_day": "3000.00",
     "free_drops": 1, "extra_drop_rate": "1500.00", "aliases": ["PNQ-NSK", "Pune-Nsk", "पुणे-नासिक"]}
  ],
  "shipments": [
    {"lr_no": "458821", "truck_no": "MH12AB1234", "transporter_code": "SRR", "rate_line_code": "RATE-PNQ-NSK-32FT",
     "lane_from": "Pune", "lane_to": "Nashik", "vehicle_type": "32ft",
     "dispatched_at": "2026-11-26T08:00:00+05:30", "gate_in_at": "2026-11-26T18:30:00+05:30",
     "unloaded_at": "2026-11-27T12:30:00+05:30", "weight_kg": "7450", "drops": 2}
  ],
  "billed_history": [
    {"bill_no": "SRR/2611/0449", "lr_no": "458821", "charge_type": "loading", "amount": "1200.00"}
  ]
}
```
Money is a decimal **string**. Times are ISO-8601 with `+05:30`. Truck numbers are normalised (no spaces) in master data; documents may contain messy variants.

## 3. Case folder: `data/synthetic/cases/<case_id>/`
```
input/            # what the transporter sent: *.pdf, *.xlsx, *.jpg, *.ogg|*.mp3|*.wav, chat.txt
input/_sidecar/   # OFFLINE ONLY: <file>.text.txt = simulated OCR/ASR output (with realistic noise) so the
                  # pipeline can run without SIE keys. Real runs ignore this folder.
expected.json     # AuditResult ground truth
meta.json         # {"case_id","tags":["messy_ref","ask","rule_hold","duplicate","clean",...],"langs":["hi","en"],"formats":[...],"notes":"..."}
```

## 4. Offline mode
`OFFLINE_MODE=auto|1|0` (default `auto` = offline when `SIE_API_KEY` is empty).
- Offline: classify by extension + filename hints; read text from `_sidecar/<file>.text.txt`; extract with deterministic regex parsers; match with lexical/fuzzy scoring (rapidfuzz) against codes, aliases, LR and truck numbers; decide with a deterministic template (no LLM); guard with code policy checks only.
- Online: SIE for classify / read / extract / embed / rerank / guard; LLMClient for decide / reply.
- **Every** step's output records `engine` (`sie:<capability>`, `llm:<provider:model>`, `code`, `offline:<method>`) so the trace and the eval can tell them apart.

## 5. The five demo cases (must exist with these ids)
| case_id | What it shows | Inputs | Expected key outcome |
|---|---|---|---|
| `demo-01-messy-ref` | Blurry LR photo says "Pune-Nsk 32ft"; bill PDF in English | lr_photo, bill_pdf | freight line matched to `RATE-PNQ-NSK-32FT`, band high, APPROVE |
| `demo-02-detention-hold` | Hindi voice note claims 2 days of detention; POD shows unload 18 h after gate-in (< 24 h free) | voice_note (hi), pod_photo, bill_pdf | detention line HOLD, payable 0, rule `R-DET-01` |
| `demo-03-ask` | Hinglish chat: return toll on truck MH12AB1234, which did 2 trips that week; no LR given | chat_text (hi/mixed), bill_excel | toll line ASK, payable null, a Hindi question message |
| `demo-04-duplicate` | Loading charge for LR 458821, already billed on SRR/2611/0449 | bill_pdf, bill_excel | loading line DISPUTE, payable 0, rule `R-DUP-02` |
| `demo-05-clean` | Clean bill with POD; transporter writes in Hindi | bill_pdf, pod_photo, chat_text (hi) | all APPROVE, Hindi summary message, `needs_human_approval: true` |

Demo bill numbers (all SRR, Nov 2026): demo-01 `SRR/2611/0457`, demo-02 `SRR/2611/0461`, demo-03 `SRR/2611/0466`, demo-04 `SRR/2611/0470`, demo-05 `SRR/2611/0473`. demo-04 re-bills the loading charge for LR 458821 already in `billed_history` under `SRR/2611/0449`, which is what triggers `R-DUP-02`.
