# Task A2: Make the pipeline work online with real SIE

**Agent:** Codex (gpt-6.2-sol). Same ownership as Task A (`apps/api/app/**`, new alembic versions, `scripts/seed.py`, `tests/**`, `pyproject.toml`). Task B2 is editing `data/synthetic/**` and `apps/api/eval/**` at the same time: don't touch those. No `git add`/`commit`.

Read: `docs/tasks/TASK-A-pipeline.md`, `docs/tasks/CONTRACT.md`, **`docs/tasks/SIE-FINDINGS.md` (binding)**.

## Supervisor finding (bug)
Online run of `demo-01-messy-ref` and `demo-02-detention-hold` (`OFFLINE_MODE=0`, real `SIE_API_KEY` in root `.env`) crashes in extract:
```
sie_sdk.client.errors.RequestError: GLiNER2 output_schema has unsupported root keywords: ['$defs']
```
Two problems: (1) the schema sent to GLiNER2 is a Pydantic JSON schema (has `$defs`, number types); (2) the SIE failure crashed the run instead of falling back to `LLMClient` as Task A required.

## Do
1. **Extraction split** (SIE-FINDINGS §1):
   - Flat records (LR, POD, single fields) → GLiNER2 with a **generated flat all-string schema** (only `string`, string `enum`, or array of strings; no `$defs`/`$ref`/nested objects/numbers). Cast and validate the result in Pydantic (dates in DD/MM/YYYY HH:MM and ISO; Indian number formats like `7,450` and `18,400.00`).
   - Bill line tables (PDF markdown, OCR text) → SIE-hosted LLM via `LLMClient` `sie:` provider with a JSON schema (`settings.sie_extract_llm_model`, default `Qwen/Qwen3.8-27B-FP8`). Excel stays direct openpyxl.
   - **Any** SIE error or validation failure → fall back (GLiNER2 → SIE LLM → configured `LLM_FALLBACK_MODEL` if set → offline regex on the read text), recording each attempt and its error in the step output. A run must never crash because one model failed. Only fail the bill if nothing could extract the lines.
2. **Defaults from the catalogue** (SIE-FINDINGS §7) in `config.py`: classify `knowledgator/gliclass-instruct-large-v1.0`, rerank `Qwen/Qwen3-Reranker-0.6B`, extract `fastino/gliner2-large-v1`, chat `Qwen/Qwen3.8-27B-FP8`, OCR `zai-org/GLM-OCR`, STT `openai/whisper-large-v3-turbo`, embed `BAAI/bge-m3`. `LLM_DECIDE_MODEL` / `LLM_REPLY_MODEL` default to `sie:Qwen/Qwen3.8-27B-FP8`. Update `.env.example` comments only if you must; don't edit `.env` (it holds the user's key).
3. **Guard** (SIE-FINDINGS §3): code policy (keep) + dedicated SIE guard model `SIE_GUARD_MODEL` (default `Qwen/Qwen3Guard-Gen-4B`; parse its safe/unsafe output) + `superlinked/pii-redact` (or `urchade/gliner_multi_pii-v1`) to flag phone/GSTIN/account numbers that aren't the recipient's own. LLM-as-judge only if `SIE_GUARD_MODEL=llm`. Keep fail-closed. Probe the real models first (small script under `scripts/`) and adapt parsing to what they actually return.
4. **Translate**: `SIE_TRANSLATE_MODEL` (default chat model; also support `tencent/Hy-MT2-1.8B` and `google/madlad400-3b-mt`; probe their call shape first).
5. **Eval knobs** read from env so the eval harness can switch variants per run: `MATCH_RERANK=0|1` (default 1; 0 = embeddings only), `LLM_DECIDE_MODEL`, `LLM_REPLY_MODEL`, `DECIDE_ENGINE=llm|gliner-decide|rules` (`gliner-decide` = `fastino/GLiNER2.5-Decide`; probe its API first; if unusable say so), `SIE_GUARD_MODEL`, `SIE_TRANSLATE_MODEL`, `SIE_OCR_MODEL` (try `lightonai/LightOnOCR-3-4B` for Hindi). Every step output records the actual engine/model used.
6. **Audio**: `.mp3/.ogg/.wav` → Whisper online (`sie_stt_model`, Hindi), sidecar offline. Fix the transcribe call shape against the real API (probe it; the current httpx path was a guess). `voice_note.script.txt` stays accepted only as an offline fixture.
7. **Timeouts and retries**: per-call timeout (default 60 s) with one retry on 5xx/timeout. Cold models (e.g. 187 s first call) must not hang the webhook path; record latency per call in run_step.

## Done means
- `uv run ruff check . && uv run pytest -q` green (tests stay offline; add unit tests for the flat-schema generator, value casting, the extraction fallback chain with fake failing clients, and guard output parsing).
- **Online:** `OFFLINE_MODE=0 uv run python -m app.cli audit ../../data/synthetic/cases/<id>` succeeds for **all five demo cases** with real SIE. Report per case: line verdicts vs `expected.json`, which engine/model each step actually used, and total + per-step latency. If a case differs from expected, explain why (model error vs pipeline bug) and fix pipeline bugs.
- Final report: files changed, commands with results, the online table above, probe findings for guard / translate / GLiNER2.5-Decide / transcribe.
