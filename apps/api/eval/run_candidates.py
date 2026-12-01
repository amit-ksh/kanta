"""Run all online SIE candidates sequentially. This uses SIE credits."""

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    with (EVAL_DIR / "candidates.toml").open("rb") as config_file:
        config = tomllib.load(config_file)

    failed = False
    for label, overrides in config["runs"].items():
        print(f"Running {label}", flush=True)
        command = [sys.executable, str(EVAL_DIR / "run_eval.py"), "--label", label]
        for key, value in (config["defaults"] | overrides).items():
            command.extend(("--env", f"{key}={value}"))
        failed |= subprocess.run(command, check=False).returncode != 0
    failed |= subprocess.run([sys.executable, str(EVAL_DIR / "report.py")], check=False).returncode != 0
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
