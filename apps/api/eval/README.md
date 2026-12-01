# Freight audit evaluation

From the repository root, generate the corpus, migrate the API database and seed
the generated master using the API setup commands. Select the engine through the
API environment. In PowerShell, set `$env:OFFLINE_MODE = "1"` for an offline run.

```powershell
uv run --no-project python apps/api/eval/run_eval.py --label offline --env OFFLINE_MODE=1
uv run --no-project python apps/api/eval/report.py
uv run --with pytest pytest -q apps/api/eval/tests
```

Pass `--env KEY=VALUE` once per audit CLI environment override. For example,
run a single online model variant with a configured SIE key:

```powershell
uv run --no-project python apps/api/eval/run_eval.py --label sie-no-rerank --env OFFLINE_MODE=0 --env MATCH_RERANK=0
```

Run all variants in `candidates.toml` sequentially and refresh `results/REPORT.md`:

```powershell
uv run --no-project python apps/api/eval/run_candidates.py
```

Online runs use SIE credits. Model settings outside each run's overrides come
from the API environment and defaults. The runner attempts every variant,
then builds the report and exits with status 1 if any command failed.

For external results, use `--from-dir <outputs>` and save each AuditResult as
`<outputs>/<case_id>.json`. To include already measured wall time, save
`{"result": <AuditResult>, "latency_seconds": 0.125}`. Use `--cases-dir` to select
a different corpus. A missing or failed case stays in the denominators for its
expected observations, and the command exits with status 1 after saving the run.

Extraction uses multiset counts of charge type and Decimal billed amount.
Classification compares attachment filenames, removing the ingest SHA-256
prefix. Match, verdict and payable compare the bill's line numbers, counting
missing or extra lines as errors. A correct ASK on an `ask` case leaves the
target lines' payable and both selected match fields null. Money differences
are signed actual minus expected in INR. Guard rate uses emitted messages.
Live latency includes subprocess startup. Saved outputs without timing leave
latency unscored.
