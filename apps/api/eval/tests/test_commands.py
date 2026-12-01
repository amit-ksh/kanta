import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

EVAL_DIR = Path(__file__).resolve().parents[1]


def test_eval_overrides_environment_for_cli_only(monkeypatch, tmp_path):
    case = tmp_path / "case"
    case.mkdir()
    (case / "expected.json").write_text("{}", encoding="utf-8")
    (case / "meta.json").write_text('{"tags": []}', encoding="utf-8")
    monkeypatch.setenv("OFFLINE_MODE", "auto")
    monkeypatch.setenv("INHERITED_KEY", "kept")
    monkeypatch.syspath_prepend(str(EVAL_DIR))
    monkeypatch.setattr(sys, "argv", ["run_eval.py", "--label", "fixture", "--cases-dir", str(tmp_path),
                                      "--env", "OFFLINE_MODE=1", "--env", "UNKNOWN_KEY=a=b"])

    def audit(command, *, env, **kwargs):
        assert command[-2:] == ["audit", str(case)]
        assert env["OFFLINE_MODE"] == "1"
        assert env["INHERITED_KEY"] == "kept"
        assert env["UNKNOWN_KEY"] == "a=b"
        return subprocess.CompletedProcess(command, 0, stdout="{}")

    monkeypatch.setattr(subprocess, "run", audit)
    main = runpy.run_path(str(EVAL_DIR / "run_eval.py"))["main"]
    main.__globals__["RESULTS"] = tmp_path / "results"
    assert main() is False
    result = json.loads((tmp_path / "results" / "fixture.json").read_text(encoding="utf-8"))
    assert result["failed_cases"] == 0


def test_candidates_run_all_variants_and_report_even_on_failure(monkeypatch):
    commands = []

    def run(command, *, check):
        commands.append((Path(command[1]).name, command[2:]))
        return subprocess.CompletedProcess(command, int("sie-no-rerank" in command))

    monkeypatch.setattr(sys, "argv", ["run_candidates.py"])
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(str(EVAL_DIR / "run_candidates.py"), run_name="__main__")

    assert exit_info.value.code == 1
    assert [args[1] for name, args in commands if name == "run_eval.py"] == [
        "sie-default", "sie-no-rerank", "decide-deepseek", "decide-gemma", "decide-glm",
        "decide-gliner-decide", "guard-qwen3guard", "translate-hymt",
    ]
    assert "MATCH_RERANK=0" in commands[1][1]
    assert all("OFFLINE_MODE=0" in args for _, args in commands[:-1])
    assert commands[-1] == ("report.py", [])
