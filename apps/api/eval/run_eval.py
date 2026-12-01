"""Run the audit CLI or score previously saved AuditResult JSON files."""

import argparse
import json
import os
import re
import subprocess
from pathlib import Path
from time import perf_counter

from scoring import score_case, summarize

API = Path(__file__).resolve().parents[1]
DEFAULT_CASES = API.parents[1] / "data" / "synthetic" / "cases"
RESULTS = Path(__file__).with_name("results")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def audit(case, sender, env):
    command = ["uv", "run", "python", "-m", "app.cli", "audit", str(case.resolve())]
    if sender:
        command.extend(("--sender", sender))
    start = perf_counter()
    try:
        process = subprocess.run(command, cwd=API, capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=180, check=True,
                                 env={**os.environ, "PYTHONIOENCODING": "utf-8", **env})
        return json.loads(process.stdout), perf_counter() - start, None
    except subprocess.CalledProcessError as exc:
        return None, perf_counter() - start, f"CLI exit {exc.returncode}: {exc.stderr.strip()[-2000:]}"
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return None, perf_counter() - start, str(exc)


def saved_audit(outputs, case_id):
    try:
        data = read_json(outputs / f"{case_id}.json")
        if isinstance(data, dict) and "result" in data:
            latency = data.get("latency_seconds")
            if latency is not None and (type(latency) not in (int, float)
                                        or not 0 <= latency < float("inf")):
                raise ValueError("invalid latency_seconds")
            return data["result"], latency, None
        return data, None, None
    except (OSError, ValueError) as exc:
        return None, None, str(exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="comparison label, e.g. offline")
    parser.add_argument("--cases-dir", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--from-dir", type=Path, metavar="OUTPUTS",
                        help="score OUTPUTS/<case_id>.json instead of launching the CLI")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE",
                        help="override an environment variable for the audit CLI (repeatable)")
    args = parser.parse_args()
    env = {}
    for item in args.env:
        key, separator, value = item.partition("=")
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            parser.error("--env requires KEY=VALUE with a valid environment variable name")
        env[key] = value
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.label):
        parser.error("--label must begin with a letter or digit and contain only letters, digits, ., _ or -")
    if args.from_dir is not None and not args.from_dir.is_dir():
        parser.error(f"saved output directory does not exist: {args.from_dir}")
    cases = sorted(path.parent for path in args.cases_dir.glob("*/expected.json"))
    if not cases:
        parser.error(f"no cases with expected.json in {args.cases_dir}")
    master = args.cases_dir.parent / "master.json"
    senders = {item["name"]: item["phone"] for item in read_json(master)["transporters"]} if master.is_file() else {}

    results = []
    for case in cases:
        expected = read_json(case / "expected.json")
        tags = read_json(case / "meta.json")["tags"]
        if args.from_dir is None:
            actual, latency, error = audit(case, senders.get(expected.get("transporter_name")), env)
        else:
            actual, latency, error = saved_audit(args.from_dir, case.name)
        if error is None:
            try:
                if not isinstance(actual, dict):
                    raise ValueError("expected an AuditResult JSON object")
                if actual.get("case_id") not in (None, case.name):
                    raise ValueError(f"output belongs to case {actual['case_id']}")
                metrics = score_case(expected, actual, tags=tags, latency_seconds=latency)
            except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError) as exc:
                error = f"invalid AuditResult: {exc}"
        if error is not None:
            metrics = score_case(expected, None, tags=tags, latency_seconds=latency)
            print(f"{case.name}: {error}", flush=True)
        results.append({"case_id": case.name, "tags": tags, "error": error, "metrics": metrics})

    failures = sum(case["error"] is not None for case in results)
    summary = summarize([case["metrics"] for case in results])
    report = {
        "label": args.label,
        "source": "cli" if args.from_dir is None else "saved",
        "case_count": len(results),
        "failed_cases": failures,
        "summary": summary,
        "cases": results,
    }
    RESULTS.mkdir(exist_ok=True)
    destination = RESULTS / f"{args.label}.json"
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"case_count": len(results), "failed_cases": failures, **summary}, indent=2))
    print(f"Wrote {destination}")
    return bool(failures)


if __name__ == "__main__":
    raise SystemExit(main())
