"""Run a command, keep its output and turn it into test results."""

from __future__ import annotations

import json
import os
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from .junit_parser import analyze_junit
from .models import ERROR, FAILED, FAILING, PASSED, SKIPPED, XFAIL, AnalysisResult, TestResult
from .pytest_parser import parse_pytest_text
from .reports import write_reports

JUNIT_FILE = "junit.xml"
LOG_FILE = "test_run.log"
OUTPUT_FILE = "command_output.txt"


class RunOutcome(NamedTuple):
    result: AnalysisResult
    exit_code: int
    elapsed: float
    log_path: Path


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def is_pytest_command(command: list[str]) -> bool:
    names = [Path(part).name for part in command]
    return (
        "pytest" in names
        or "py.test" in names
        or any(names[i] == "-m" and names[i + 1] == "pytest" for i in range(len(names) - 1))
    )


def with_junit_report(command: list[str], junit_path: Path) -> list[str]:
    """Ask pytest for a JUnit XML report unless the command already writes one."""
    already_set = any(part.startswith(("--junitxml", "--junit-xml")) for part in command)
    if already_set or not is_pytest_command(command):
        return command
    return [*command, f"--junitxml={junit_path}"]


def _command_result(exit_code: int, raw_output: str, elapsed: float) -> AnalysisResult:
    """One pass/fail result for commands that are not a recognised test runner."""
    error = None
    if exit_code != 0:
        last_line = next((line.strip() for line in reversed(raw_output.splitlines()) if line.strip()), "")
        error = last_line or f"Command exited with code {exit_code}"
    status = PASSED if exit_code == 0 else FAILED
    test = TestResult("TestCommand", status, elapsed, error)
    return AnalysisResult(tests=[test], errors=int(exit_code != 0), warnings=0)


def _normalised_log(result: AnalysisResult, timestamp: str) -> str:
    """A human-readable log in the format `testlog analyze` understands."""
    lines: list[str] = []
    for test in result.tests:
        name = "_".join(test.name.split())
        if test.status == ERROR and "::" not in name:
            lines.append(f"[{timestamp}] INFO {name} started")
        level = "ERROR" if test.status in FAILING else "INFO"
        lines.append(f"[{timestamp}] {level} {name} {test.status}")
        if test.status in FAILING:
            lines.append(f"[{timestamp}] ERROR {test.error or 'Test failed; see ' + OUTPUT_FILE}")
    return "\n".join(lines) + "\n"


def write_junit(result: AnalysisResult, path: Path) -> None:
    """Write results as JUnit XML so any CI dashboard (and `testlog`) can read them."""
    suite = ET.Element(
        "testsuite",
        name="testlog",
        tests=str(result.total_tests),
        failures=str(sum(t.status == FAILED for t in result.tests)),
        errors=str(sum(t.status == ERROR for t in result.tests)),
        skipped=str(result.skipped),
    )
    for test in result.tests:
        case = ET.SubElement(suite, "testcase", name=test.name)
        if test.duration is not None:
            case.set("time", f"{test.duration:.3f}")
        if test.status in (FAILED, ERROR):
            ET.SubElement(case, test.status.lower(), message=test.error or "")
        elif test.status in (SKIPPED, XFAIL):
            child = ET.SubElement(case, "skipped", message=test.error or "")
            if test.status == XFAIL:
                child.set("type", "pytest.xfail")
        if test.flaky:
            ET.SubElement(case, "rerunFailure")
    root = ET.Element("testsuites")
    root.append(suite)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def run_command(command: list[str], output_dir: Path, timeout: float | None = None) -> RunOutcome:
    """Execute a command and save its output, a normalised log and reports.

    For pytest, a JUnit XML report is requested and parsed (durations and
    failure messages included); otherwise verbose pytest console output is
    parsed. Any other command becomes a single pass/fail result.
    """
    if not command:
        raise ValueError("Provide a command after --, for example: python -m pytest")

    output_dir.mkdir(parents=True, exist_ok=True)
    junit_path = (output_dir / JUNIT_FILE).resolve()
    if junit_path.exists():
        junit_path.unlink()
    actual_command = with_junit_report(command, junit_path)

    started_at = _timestamp()
    start_clock = time.perf_counter()
    try:
        completed = subprocess.run(
            actual_command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        exit_code, raw_output = completed.returncode, completed.stdout or ""
    except subprocess.TimeoutExpired as expired:
        partial = expired.stdout or ""
        raw_output = (partial.decode("utf-8", "replace") if isinstance(partial, bytes) else partial) + (
            f"\nCommand timed out after {timeout}s\n"
        )
        exit_code = 124
    elapsed = round(time.perf_counter() - start_clock, 3)
    finished_at = _timestamp()

    output_path = output_dir / OUTPUT_FILE
    output_path.write_text(raw_output, encoding="utf-8")

    result = analyze_junit(junit_path) if junit_path.is_file() else None
    from_pytest_junit = result is not None and bool(result.tests)
    if result is None or not result.tests:
        result = parse_pytest_text(raw_output, OUTPUT_FILE)
        result.notes.clear()
    if not result.tests or (exit_code != 0 and not result.failed_tests):
        # Nothing parsed, or the command failed without a failing test (e.g. a
        # collection error): record the command itself so the failure shows.
        result = AnalysisResult.merge([result, _command_result(exit_code, raw_output, elapsed)])
        from_pytest_junit = False
    if not from_pytest_junit:
        write_junit(result, junit_path)

    log_path = output_dir / LOG_FILE
    log_path.write_text(_normalised_log(result, finished_at), encoding="utf-8")
    write_reports(result, output_dir)

    (output_dir / "run.json").write_text(
        json.dumps(
            {
                "command": actual_command,
                "exit_code": exit_code,
                "started_at": started_at,
                "duration_seconds": elapsed,
                "log_file": LOG_FILE,
                "raw_output_file": OUTPUT_FILE,
                "junit_file": JUNIT_FILE,
                "source_file": JUNIT_FILE,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return RunOutcome(result, exit_code, elapsed, log_path)
