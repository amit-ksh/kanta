# Task B: Synthetic data + evaluation harness

**Agent:** Codex (gpt-6.2-sol). **Repo:** `D:\personal\apps\freight-audit-agent`. **Supervisor:** Claude (reviews your diff and runs the checks).

Read first: `AGENTS.md`, `docs/tasks/CONTRACT.md` (binding), `apps/api/app/schemas/audit.py` (the ground-truth shape), `apps/api/app/rules/engine.py` (so expected payables follow the real rules), `docs/research/04-demo-script-notes.md`.

## You own (only edit these)
- `data/synthetic/**`
- `apps/api/eval/**`
- `apps/api/scripts/gen_synthetic.py` (and helper modules under `apps/api/scripts/synth/`)

**Do NOT touch:** `apps/api/app/**`, `apps/web/**`, `apps/api/pyproject.toml`, `docs/**`, `design/**`, root files. Don't run `git add` or `git commit`. Another agent is rewriting the pipeline in `apps/api/app/**` at the same time.
Dependencies: if you need packages (Pillow, reportlab, openpyxl, numpy), run your scripts with `uv run --with pillow --with reportlab --with openpyxl python ...` instead of editing pyproject.toml.

## Build
1. **Generator** `apps/api/scripts/gen_synthetic.py --seed 42 --cases 50 --out data/synthetic` (deterministic for a given seed):
   - `master.json` per CONTRACT §2: 3 transporters (SRR Shree Ram Roadlines – hi; plus two others, one preferring en), ~12 rate lines across Maharashtra/Gujarat lanes and 20ft/32ft/trailer vehicle types with realistic INR rates, codes like `RATE-PNQ-NSK-32FT` and messy aliases (abbreviations, typos, Hindi Devanagari place names), ~60 shipments, some billed_history.
   - **The five demo cases** from CONTRACT §5 with exactly those ids and outcomes, built around shipment LR 458821 / truck MH12AB1234 / Shree Ram Roadlines / bill SRR/2611/0457 to match the UI mock.
   - **45 more cases** with a realistic mix: ~50% clean, and the rest spread across messy refs, detention within and beyond free time, extra drops, duplicates, wrong vehicle-type rate (R-VEH-01), rate overcharge (R-RATE-01), ambiguous truck (ASK), no-match lane (ASK with no candidates). ~40% Hindi or Hinglish senders.
   - **Documents** in `input/`:
     - Bill PDFs (reportlab): a transporter letterhead, bill no., date, line table, GST line, total.
     - Excel bills (openpyxl) for some cases.
     - **LR and POD photos** (Pillow): render a paper-like form (lorry receipt / delivery proof with stamp, handwritten-looking fields via a script-like font if available else regular), then degrade it: slight rotation, perspective-ish skew, blur, JPEG noise, uneven lighting. Use `Noto Sans Devanagari` for any Hindi (download the TTF into `data/synthetic/_fonts/` from Google Fonts' GitHub if not present; if download fails, keep Hindi out of images and note it).
     - **Voice notes:** write the Hindi/Hinglish script to `input/voice_note.script.txt` (what the driver says, natural spoken Hindi in Devanagari). Real audio comes later via TTS; leave a `voice_note.ogg` only if you can produce real speech, never a silent or fake file.
     - `chat.txt` for WhatsApp text (Hinglish/Hindi/English as the case needs).
   - `input/_sidecar/<file>.text.txt` for every non-text file: simulated OCR/ASR output with realistic noise (OCR: O↔0, l↔1, dropped spaces, line breaks; ASR: Devanagari transcript of the script). This is what offline mode reads.
   - `expected.json` (AuditResult) and `meta.json` per CONTRACT §3. Expected payables must follow `app/rules/engine.py` exactly (import and call it from the generator if convenient, it's pure Python) and the bands in `app/schemas/core.py`.
   - `data/synthetic/README.md`: what's in the set, the case-tag distribution table, and how to regenerate.
2. **Eval harness** `apps/api/eval/run_eval.py`:
   - Runs every case through `uv run python -m app.cli audit <case_dir>` (subprocess; the pipeline agent implements it), or `--from-dir <outputs>` to score saved outputs.
   - Scores against `expected.json`: document classification accuracy; line extraction (charge_type + billed_amount) precision/recall/F1; match accuracy on `matched_rate_line_code` / `matched_shipment_lr` (counting "correctly said no match"); verdict accuracy (overall + confusion matrix); **ask-vs-guess** (on cases tagged `ask`, did it ASK instead of picking?); payable exactness (₹ difference); reply language correctness; guard pass rate; latency per case.
   - `--label <name>` tags a run (e.g. `offline`, `sie-rerank`, `sie-no-rerank`, `llm-qwen`), writes `apps/api/eval/results/<label>.json`, and `apps/api/eval/report.py` renders a Markdown comparison table across labels (`apps/api/eval/results/REPORT.md`).
   - Unit tests for the scorers in `apps/api/eval/tests/` (pure functions, run with `uv run --with pytest pytest apps/api/eval/tests`).

## Done means
- `uv run ... python apps/api/scripts/gen_synthetic.py --seed 42 --cases 50 --out data/synthetic` runs clean and is deterministic (run twice, hash `master.json` and all `expected.json`, they must match).
- Spot check: list the 5 demo cases' files and print their `expected.json` line verdicts in your report.
- Eval scorer tests pass. If `python -m app.cli` already works when you finish, run the eval with `--label offline` and include the summary; if it doesn't exist yet, say so.
- Final report: files created, commands run with results, the case distribution table, and anything in the contract you think should change.
