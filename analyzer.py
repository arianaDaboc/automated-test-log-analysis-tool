"""Parsing and reporting primitives for automated test logs."""

from __future__ import annotations

import re
import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

LOG_LINE = re.compile(
    r"^\[(?P<timestamp>[^\]]+)\]\s+"
    r"(?P<level>INFO|WARNING|ERROR)\s+(?P<message>.*)$",
    re.IGNORECASE,
)
TEST_START = re.compile(r"^(?P<name>\S+)\s+started\b", re.IGNORECASE)
# Uppercase status tokens distinguish test outcomes from diagnostics such as "assertion failed".
TEST_FINISH = re.compile(r"^(?P<name>\S+)\s+(?P<status>PASSED|FAILED)$")
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class TestResult:
    name: str
    status: str
    duration: float | None = None
    error: str | None = None


@dataclass
class AnalysisResult:
    tests: list[TestResult]
    errors: int
    warnings: int

    @property
    def total_tests(self) -> int:
        return len(self.tests)

    @property
    def passed(self) -> int:
        return sum(test.status == "PASSED" for test in self.tests)

    @property
    def failed(self) -> int:
        return sum(test.status == "FAILED" for test in self.tests)

    @property
    def success_rate(self) -> float:
        return round(self.passed / self.total_tests * 100, 1) if self.total_tests else 0.0


def _parse_timestamp(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, TIMESTAMP_FORMAT)
    except ValueError:
        return None


def analyze_log(path: Path) -> AnalysisResult:
    """Parse a timestamped log, returning test outcomes and diagnostic counts."""
    starts: dict[str, datetime] = {}
    results: list[TestResult] = []
    levels: Counter[str] = Counter()
    last_failed_test: TestResult | None = None

    with path.open(encoding="utf-8") as log_file:
        for raw_line in log_file:
            match = LOG_LINE.match(raw_line.strip())
            if not match:
                continue

            timestamp = _parse_timestamp(match.group("timestamp"))
            level = match.group("level").upper()
            message = match.group("message").strip()

            started = TEST_START.match(message)
            if started:
                name = started.group("name")
                if timestamp:
                    starts[name] = timestamp
                last_failed_test = None
                continue

            finished = TEST_FINISH.match(message)
            if finished:
                name = finished.group("name")
                status = finished.group("status").upper()
                start_time = starts.get(name)
                duration = (timestamp - start_time).total_seconds() if timestamp and start_time else None
                result = TestResult(name=name, status=status, duration=duration)
                results.append(result)
                last_failed_test = result if status == "FAILED" else None
                continue

            if level == "ERROR":
                levels[level] += 1
                if last_failed_test and last_failed_test.error is None:
                    last_failed_test.error = message
            elif level == "WARNING":
                levels[level] += 1

    return AnalysisResult(
        tests=results,
        errors=levels["ERROR"],
        warnings=levels["WARNING"],
    )


def summary_dict(result: AnalysisResult) -> dict[str, int | float]:
    return {
        "total_tests": result.total_tests,
        "passed": result.passed,
        "failed": result.failed,
        "errors": result.errors,
        "warnings": result.warnings,
        "success_rate": result.success_rate,
    }


def print_summary(result: AnalysisResult) -> None:
    summary = summary_dict(result)
    print(f"Total tests: {summary['total_tests']}")
    print(f"Passed: {summary['passed']}")
    print(f"Failed: {summary['failed']}")
    print(f"Errors: {summary['errors']}")
    print(f"Warnings: {summary['warnings']}")
    print(f"Success rate: {summary['success_rate']}%")

    failed_tests = [test for test in result.tests if test.status == "FAILED"]
    if failed_tests:
        print("\nFAILED TESTS\n--------------------------------")
        for test in failed_tests:
            print(test.name)
            print(f"Reason: {test.error or 'No error message found'}")
            duration = f"{test.duration:.1f}s" if test.duration is not None else "unknown"
            print(f"Duration: {duration}")


def tests_as_dicts(result: AnalysisResult) -> list[dict[str, str | float | None]]:
    return [asdict(test) for test in result.tests]


def analyze_path(path: Path) -> AnalysisResult:
    """Analyze one log file or combine all .log files in a directory."""
    if path.is_file():
        return analyze_log(path)
    if not path.is_dir():
        raise FileNotFoundError(path)
    log_files = sorted(path.rglob("*.log"))
    if not log_files:
        raise ValueError(f"No .log files found in {path}")

    results = [analyze_log(log_file) for log_file in log_files]
    return AnalysisResult(
        tests=[test for result in results for test in result.tests],
        errors=sum(result.errors for result in results),
        warnings=sum(result.warnings for result in results),
    )


def compare_results(before: AnalysisResult, after: AnalysisResult) -> dict[str, int | float]:
    """Return after-minus-before changes for key test metrics."""
    old = summary_dict(before)
    new = summary_dict(after)
    keys = ("total_tests", "passed", "failed", "errors", "warnings", "success_rate")
    return {key: new[key] - old[key] for key in keys}


def write_reports(result: AnalysisResult, output_dir: Path) -> tuple[Path, Path]:
    """Write a machine-readable summary and one CSV row per test."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "summary.json"
    csv_path = output_dir / "results.csv"

    payload = summary_dict(result)
    payload["tests"] = tests_as_dicts(result)
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["name", "status", "duration", "error"])
        writer.writeheader()
        writer.writerows(tests_as_dicts(result))

    return json_path, csv_path
