"""Run history: one JSON line per analysed run, so trends survive between runs.

The file is append-only JSON Lines (``.testlog/history.jsonl`` by default):
easy to read, diff, commit or cache in CI, and safe to append to concurrently.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import AnalysisResult, TestResult
from .reports import summary_dict

DEFAULT_HISTORY = Path(".testlog") / "history.jsonl"
FORMAT_VERSION = 1


@dataclass
class HistoryRun:
    timestamp: str
    source: str
    result: AnalysisResult
    exit_code: int | None = None


def append_run(
    result: AnalysisResult,
    path: Path,
    source: str,
    exit_code: int | None = None,
    timestamp: datetime | None = None,
) -> None:
    """Append one run (summary plus every test's status and duration)."""
    moment = (timestamp or datetime.now(timezone.utc)).astimezone(timezone.utc)
    record: dict[str, Any] = {
        "version": FORMAT_VERSION,
        "timestamp": moment.isoformat(timespec="seconds"),
        "source": source,
        "summary": summary_dict(result),
        "tests": [
            {"name": t.name, "status": t.status, "duration": t.duration, "flaky": t.flaky}
            | ({"error": t.error} if t.error and t.status in ("FAILED", "ERROR") else {})
            for t in result.tests
        ],
    }
    if exit_code is not None:
        record["exit_code"] = exit_code
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as history_file:
        history_file.write(json.dumps(record, separators=(",", ":")) + "\n")


def _from_record(record: dict[str, Any]) -> HistoryRun:
    tests = [
        TestResult(
            name=str(item["name"]),
            status=str(item["status"]),
            duration=item.get("duration"),
            error=item.get("error"),
            flaky=bool(item.get("flaky", False)),
        )
        for item in record.get("tests", [])
    ]
    summary = record.get("summary", {})
    result = AnalysisResult(tests=tests, errors=int(summary.get("errors", 0)), warnings=int(summary.get("warnings", 0)))
    return HistoryRun(str(record.get("timestamp", "")), str(record.get("source", "")), result, record.get("exit_code"))


def load_runs(path: Path, last: int | None = None) -> list[HistoryRun]:
    """Read runs oldest first; `last` keeps only the most recent N.

    Damaged lines (e.g. from an interrupted write) are skipped.
    """
    if not path.is_file():
        raise FileNotFoundError(f"No run history at {path}. Record runs with --history first.")
    runs: list[HistoryRun] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            runs.append(_from_record(json.loads(line)))
        except (ValueError, KeyError, TypeError):
            continue
    if last is not None and last > 0:
        runs = runs[-last:]
    return runs


@dataclass
class TestTiming:
    __test__ = False

    name: str
    average: float
    maximum: float
    runs: int


def slowest_on_average(runs: list[HistoryRun], count: int) -> list[TestTiming]:
    """Tests with the highest average duration across the given runs."""
    durations: dict[str, list[float]] = {}
    for run in runs:
        for test in run.result.tests:
            if test.duration:
                durations.setdefault(test.name, []).append(test.duration)
    timings = [
        TestTiming(name, round(sum(values) / len(values), 3), max(values), len(values))
        for name, values in durations.items()
    ]
    return sorted(timings, key=lambda timing: timing.average, reverse=True)[:count]
