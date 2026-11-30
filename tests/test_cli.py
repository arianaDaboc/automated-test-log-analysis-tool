import json
import sys
from pathlib import Path

from testlog.cli import main

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).parent / "data"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_analyze_json_and_no_files_by_default(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["analyze", str(ROOT / "sample.log"), "--format", "json"]) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["failed"] == 1
    assert not (tmp_path / "reports").exists()


def test_analyze_writes_all_reports(tmp_path, capsys):
    out = tmp_path / "reports"
    assert main(["analyze", str(DATA / "pytest_junit.xml"), "--output", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["report.html", "report.md", "results.csv", "summary.json"]
    assert "test_p[a b]" in (out / "report.html").read_text(encoding="utf-8")


def test_fail_on_failures(capsys):
    assert main(["analyze", str(ROOT / "sample.log"), "--fail-on-failures"]) == 1


def test_github_summary(tmp_path, capsys, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    main(["analyze", str(ROOT / "sample.log"), "--github-summary"])
    text = summary.read_text(encoding="utf-8")
    assert "| 2 | 1 | 1 |" in text
    assert "TestPayment" in text


def test_compare_lists_tests_and_fails_on_regression(tmp_path, capsys):
    before = write(tmp_path / "before" / "run.log", "[2026-10-08 12:00:00] INFO A PASSED\n")
    after = write(tmp_path / "after" / "run.log", "[2026-10-08 12:00:00] INFO A FAILED\n")

    assert main(["compare", str(before.parent), str(after.parent)]) == 0
    assert "NEW FAILURES (1)" in capsys.readouterr().out
    assert main(["compare", str(before.parent), str(after.parent), "--fail-on-regression"]) == 1


def test_flaky_command(tmp_path, capsys):
    runs = [
        write(tmp_path / f"run{i}.log", f"[2026-10-08 12:00:00] INFO A {status}\n")
        for i, status in enumerate(["PASSED", "FAILED", "PASSED"])
    ]
    assert main(["flaky", *map(str, runs)]) == 0
    assert "A: PASSED FAILED PASSED" in capsys.readouterr().out


def test_unrecognised_file_warns(tmp_path, capsys):
    path = write(tmp_path / "notes.log", "nothing to see\n")
    main(["analyze", str(path)])
    assert "Warning:" in capsys.readouterr().err


def test_run_real_pytest_uses_junit_and_reanalyses(tmp_path, capsys):
    write(tmp_path / "suite" / "test_demo.py", "def test_ok():\n    pass\n\ndef test_bad():\n    assert 1 == 2\n")
    out = tmp_path / "run"

    code = main(
        [
            "run",
            "--output",
            str(out),
            "--",
            sys.executable,
            "-m",
            "pytest",
            str(tmp_path / "suite"),
            "-q",
            "-p",
            "no:cacheprovider",
        ]
    )

    assert code == 1
    assert (out / "junit.xml").is_file()
    assert json.loads((out / "run.json").read_text())["source_file"] == "junit.xml"
    capsys.readouterr()
    # Analysing the run folder counts each test once (not from log + xml + output).
    assert main(["analyze", str(out), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert (payload["total_tests"], payload["failed"]) == (2, 1)
