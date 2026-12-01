# Task A3: Explanation, reply and trace quality

**Agent:** Codex (gpt-6.2-sol). Ownership as Task A (`apps/api/app/**`, `tests/**`, `scripts/**` except gen_synthetic/synth). Task C is editing `apps/web/**` at the same time: don't touch it. **API changes must be additive** (new optional fields only; don't rename or remove fields the frontend may already use). No `git add`/`commit`. Root `.env` has real keys; never print or edit it. `.env` now sets `LLM_DECIDE_MODEL` and `LLM_REPLY_MODEL` to `sie:Qwen/Qwen3.8-27B-FP8`.

## Supervisor findings (online run of `demo-02-detention-hold`)
- Verdict is right (detention ₹6,000 → HOLD), but the explanation is the generic template: *"The recorded detention does not support a payable charge."* The LLM copied the supplied explanation (`rejected=[]`).
- `rule_ids` = `['R-DUP-02', 'R-DET-01']` on a line that is **not** a duplicate: the list holds every rule evaluated, not the ones that decided the verdict.
- The Hindi summary is: `नमस्ते, माल ढुलाई बिल की जाँच का सारांश। लाइन 1: रोक पर। धन्यवाद।`. It gives no amount, no reason and no next step.
- The trace shows `extract` as only `llm:sie:Qwen…`; GLM-OCR / Whisper / docling / GLiNER2 calls inside classify/extract are invisible.

## Do
1. **Fact-based explanations.** Each rule result already has `facts`. Build a deterministic **evidence sentence** per line from the facts that decided it (e.g. R-DET-01: "Gate-in 26/11 18:30, unloaded 27/11 12:30: 18 h, within the 24 h free time. Detention not payable." R-DUP-02: "LR 458821 loading ₹1,200 already billed on SRR/2611/0449." R-DRP-01: "2 drops; contract includes 1 free drop; extra drop billed at ₹2,500, contract rate ₹1,500." Match: "'Pune-Nsk 32ft' matched RATE-PNQ-NSK-32FT (0.91)."). Store it in a new optional `AuditLine.evidence_summary`? **No:** `audit.py` is the fixed contract, so put it in `explanation` (the field exists) and keep the LLM's job to **rephrase it more naturally without adding or changing any number, date or id**. Validate: every number/date/LR/rate code in the LLM text must appear in the facts sentence; otherwise use the deterministic sentence. Prompt must not hand the LLM a pre-written explanation to copy.
2. **`rule_ids` = the rules that drove the verdict** (failed rules, or for APPROVE the main passed rule, e.g. R-RATE-01). Keep all evaluated rules with pass/fail + facts in the `rules` step output for the trace.
3. **Useful replies** in the sender's language (hi/en). The summary covers: bill no., total billed → payable **"sent for approval"** (never "paid"), one line per non-APPROVE line with amount and the short reason, ASK questions clearly marked, and a polite closing ("कोई सवाल हो तो इसी नंबर पर जवाब दें"). Natural, respectful Hindi (आप form), no accusation words. Same fact-validation as above for numbers in LLM-written replies; fall back to an improved template (write good Hindi and English templates). Guard unchanged (fail-closed).
4. **Trace sub-calls.** Every step's output gets `calls: [{capability, engine, model, latency_ms, ok, error?, input_preview, output_preview}]` covering each SIE/LLM call it made (OCR, docling, Whisper, GLiClass, GLiNER2, embed, rerank, Qwen, Qwen3Guard, pii-redact, translate). Keep step-level `engine` as the main one but make sure SIE calls are visible. Previews ≤ 200 chars.
5. **Voice evidence.** Whisper returned no segment timestamps. Request word/segment timestamps if the API supports it (probe `timestamp_granularities` / `verbose_json` segments); if not, store `t_start=0, t_end=<duration>` for voice-derived fields and say so in the report.
6. Tests (offline): explanation builder per rule, the number/id validator (LLM adds a wrong amount → fallback), rule_ids semantics, Hindi/English summary templates (contain bill no., payable, "approval" wording, no "paid"), `calls` present on steps.

## Done means
- `uv run ruff check . && uv run pytest -q` green.
- Online (`OFFLINE_MODE=0`): run all five demo cases; paste in the report, per case, each line's verdict + explanation and the full outbound message text (Hindi as UTF-8; set `PYTHONIOENCODING=utf-8`), plus the list of `calls` capabilities per step for demo-02.
- Final report: files changed, commands with results, timestamp finding.
