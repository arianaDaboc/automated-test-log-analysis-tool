import json
from datetime import datetime, timezone

import pytest

from testlog.cli import main
from testlog.history import append_run, load_runs, slowest_on_average
from testlog.models import AnalysisResult, TestResult


def result(*tests):
    return AnalysisResult(list(tests), errors=0, warnings=0)


def write_log(path, lines):
    path.write_text("".join(f"[2026-10-08 12:00:0{i}] INFO {line}\n" for i, line in enumerate(lines)), encoding="utf-8")
    return path


def test_append_and_load_round_trip(tmp_path):
    history = tmp_path / "h" / "history.jsonl"
    first = result(TestResult("a", "PASSED", 1.5), TestResult("b", "FAILED", 0.2, "boom"))
    append_run(first, history, "run1", exit_code=1, timestamp=datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc))
    append_run(result(TestResult("a", "PASSED", 2.5)), history, "run2")

    runs = load_runs(history)

    assert [run.source for run in runs] == ["run1", "run2"]
    assert runs[0].timestamp == "2026-11-30T12:00:00+00:00"
    assert runs[0].exit_code == 1
    assert runs[0].result.tests == first.tests
    assert len(history.read_text(encoding="utf-8").splitlines()) == 2


def test_last_and_damaged_lines(tmp_path):
    history = tmp_path / "history.jsonl"
    for name in ("r1", "r2", "r3"):
        append_run(result(TestResult("a", "PASSED")), history, name)
    with history.open("a", encoding="utf-8") as f:
        f.write('{"truncated": \n')

    assert [run.source for run in load_runs(history, last=2)] == ["r2", "r3"]


def test_missing_history_explains_how_to_record(tmp_path):
    with pytest.raises(FileNotFoundError, match="--history"):
        load_runs(tmp_path / "none.jsonl")


def test_slowest_on_average():
    runs_results = [
        result(TestResult("fast", "PASSED", 0.1), TestResult("slow", "PASSED", 2.0)),
        result(TestResult("fast", "PASSED", 0.3), TestResult("slow", "PASSED", 4.0)),
    ]
    from testlog.history import HistoryRun

    runs = [HistoryRun("t", "s", r) for r in runs_results]
    top = slowest_on_average(runs, 1)
    assert [(t.name, t.average, t.maximum, t.runs) for t in top] == [("slow", 3.0, 4.0, 2)]


def test_nothing_saved_without_flag(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    log = write_log(tmp_path / "run.log", ["A PASSED"])
    main(["analyze", str(log)])
    assert not (tmp_path / ".testlog").exists()


def test_flaky_and_history_from_saved_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for status in ("PASSED", "FAILED", "PASSED"):
        log = write_log(tmp_path / "run.log", ["A started", f"A {status}", "B started", "B PASSED"])
        assert main(["analyze", str(log), "--save-history"]) == 0
    assert len((tmp_path / ".testlog" / "history.jsonl").read_text().splitlines()) == 3
    capsys.readouterr()

    assert main(["flaky"]) == 0
    assert "A: PASSED FAILED PASSED" in capsys.readouterr().out

    assert main(["history", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [run["failed"] for run in payload["runs"]] == [0, 1, 0]
    assert payload["slowest"][0]["average"] == 1.0

    assert main(["history"]) == 0
    assert "Slowest tests on average" in capsys.readouterr().out


def test_history_file_option_and_env(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    custom = tmp_path / "ci" / "runs.jsonl"
    monkeypatch.setenv("TESTLOG_HISTORY", str(custom))
    log = write_log(tmp_path / "run.log", ["A PASSED"])
    main(["analyze", str(log), "--save-history"])
    assert custom.is_file()

    other = tmp_path / "other.jsonl"
    main(["analyze", str(log), "--save-history", "--history-file", str(other)])
    assert other.is_file()


def test_flaky_needs_two_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    log = write_log(tmp_path / "run.log", ["A PASSED"])
    main(["analyze", str(log), "--save-history"])
    assert main(["flaky"]) == 2
    assert "at least two runs" in capsys.readouterr().err


def test_run_saves_history_with_exit_code(tmp_path, capsys):
    import sys

    history = tmp_path / "h.jsonl"
    code = main(
        [
            "run",
            "--output",
            str(tmp_path / "out"),
            "--save-history",
            "--history-file",
            str(history),
            "--",
            sys.executable,
            "-c",
            "raise SystemExit(3)",
        ]
    )
    assert code == 3
    assert load_runs(history)[0].exit_code == 3
