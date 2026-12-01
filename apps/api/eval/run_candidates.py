"""Run all online SIE candidates sequentially. This uses SIE credits."""

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+", metavar="LABEL", help="run just these candidates")
    parser.add_argument("--cases-file", help="restrict runs to the case ids in this file")
    parser.add_argument("--workers", default="1", help="cases audited concurrently per run")
    parser.add_argument("--suffix", default="", help="append to each run label (e.g. -subset20)")
    args = parser.parse_args()
    with (EVAL_DIR / "candidates.toml").open("rb") as config_file:
        config = tomllib.load(config_file)

    failed = False
    for label, overrides in config["runs"].items():
        if args.only and label not in args.only:
            continue
        print(f"Running {label}", flush=True)
        command = [sys.executable, str(EVAL_DIR / "run_eval.py"), "--label", label + args.suffix]
        if args.cases_file:
            command.extend(("--cases-file", args.cases_file))
        if args.workers != "1":
            command.extend(("--workers", args.workers))
        for key, value in (config["defaults"] | overrides).items():
            command.extend(("--env", f"{key}={value}"))
        failed |= subprocess.run(command, check=False).returncode != 0
    failed |= subprocess.run([sys.executable, str(EVAL_DIR / "report.py")], check=False).returncode != 0
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
