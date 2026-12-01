# Task B2: Data and eval follow-up

**Agent:** Codex (gpt-6.2-sol). Same ownership as Task B (`data/synthetic/**`, `apps/api/eval/**`, `apps/api/scripts/gen_synthetic.py`, `apps/api/scripts/synth/**`). Task A is still editing `apps/api/app/**`: don't touch it. No `git add`/`commit`.

Read: `docs/tasks/TASK-B-data-eval.md`, `docs/tasks/CONTRACT.md`, `docs/tasks/SIE-FINDINGS.md`, `data/synthetic/README.md`, `apps/api/eval/README.md`.

## Supervisor decisions on your contract questions
- **Voice notes:** a real audio file is the input. The spoken script is **ground truth**, not input. Move it to `<case>/truth/voice_note.script.txt`. `input/` holds `voice_note.mp3`; `input/_sidecar/voice_note.mp3.text.txt` holds the simulated ASR. Classify target for `.mp3/.ogg/.wav` = `voice_note`.
- **No-match:** keep low-confidence candidates in `match_candidates` (the UI shows them) with `matched_*` = null. The eval scores the selected ids only. Document this in the CONTRACT section of `data/synthetic/README.md`.

## Do
1. **Real Hindi audio** for every voice-note case: gTTS (`uv run --with gtts`), `lang="hi"`, saved as `input/voice_note.mp3`. Keep it deterministic: cache by a hash of the script text under `data/synthetic/_audio_cache/` so regeneration doesn't re-download; if the network fails, fail loudly and never write a fake or silent file. Add 2–3 more voice cases among the 45 so at least 6 cases have audio. Add light realism if easy (mix in low-level road/engine noise with numpy, mono 16 kHz is fine), but intelligibility comes first.
2. **Messier photos:** for cases tagged `messy_ref` (including `demo-01-messy-ref`), increase degradation: stronger blur, a shadow gradient across part of the page, lower JPEG quality, a slight crease line, keeping LR/truck/lane **barely legible to a human**. Keep the clean look for `clean` cases. Keep determinism.
3. **Eval candidates (online):** `run_eval.py` already takes `--label`. Add `--env KEY=VALUE` (repeatable), passed to the CLI subprocess, so one command runs a model variant. Add `apps/api/eval/candidates.toml` listing the runs from SIE-FINDINGS (e.g. `sie-default`, `sie-no-rerank` (`MATCH_RERANK=0`), `decide-deepseek`, `decide-gemma`, `decide-glm`, `decide-gliner-decide`, `guard-qwen3guard`, `translate-hymt`) and `run_candidates.py` that runs them all sequentially and then `report.py`. Unknown env keys are harmless; Task A will wire them. **Don't run the online candidates yourself** (it costs credits); do run `--label offline` once more to prove nothing broke.
4. Regenerate the corpus (seed 42), confirm determinism again (hash check), update `data/synthetic/README.md` (distribution table, audio list, the CONTRACT decisions above).

## Done means
- Generator deterministic (two runs, identical hashes), ≥6 cases with real `voice_note.mp3` (print durations), scripts moved to `truth/`.
- `uv run --with pytest pytest -q apps/api/eval/tests` green; offline eval runs (report the summary).
- Final report: files changed, commands with results, and paths to 2 degraded images so the supervisor can look at them.
