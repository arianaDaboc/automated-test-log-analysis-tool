"""Parser for pytest console output (``pytest -v``, optionally ``-rA`` / ``--durations``)."""

from __future__ import annotations

import re
from pathlib import Path

from .models import ERROR, FAILED, AnalysisResult, TestResult, worse_status

_STATUS = r"PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS|RERUN"
_PROGRESS = r"\[\s*\d+%\]"

# tests/test_a.py::test_x[param with spaces] SKIPPED (reason)   [ 40%]
ITEM_LINE = re.compile(
    rf"^\s*(?P<nodeid>\S+?::.+?)\s+(?P<status>{_STATUS})\b(?:\s+\((?P<reason>.*)\))?(?:\s+{_PROGRESS})?\s*$"
)
# pytest-xdist: [gw0] [ 50%] PASSED tests/test_a.py::test_x
XDIST_LINE = re.compile(rf"^\s*\[gw\d+\]\s+{_PROGRESS}\s+(?P<status>{_STATUS})\s+(?P<nodeid>\S+?::.+?)\s*$")
# Short test summary: FAILED tests/test_a.py::test_x - AssertionError: boom
SUMMARY_LINE = re.compile(rf"^(?P<status>{_STATUS})\s+(?P<nodeid>\S+?::.+?)(?:\s+-\s+(?P<reason>.*))?\s*$")
# --durations: 0.52s call     tests/test_a.py::test_x
DURATION_LINE = re.compile(r"^\s*(?P<seconds>\d+(?:\.\d+)?)s\s+(?:setup|call|teardown)\s+(?P<nodeid>\S+?::.+?)\s*$")


def looks_like_pytest(text: str) -> bool:
    return any(ITEM_LINE.match(line) or XDIST_LINE.match(line) for line in text.splitlines())


def parse_pytest_text(text: str, source: str = "pytest output") -> AnalysisResult:
    statuses: dict[str, str] = {}
    reruns: set[str] = set()
    reasons: dict[str, str] = {}
    durations: dict[str, float] = {}
    from_summary: dict[str, str] = {}

    for line in text.splitlines():
        match = ITEM_LINE.match(line) or XDIST_LINE.match(line)
        if match:
            nodeid, status = match.group("nodeid"), match.group("status")
            if status == "RERUN":
                reruns.add(nodeid)
                continue
            statuses[nodeid] = worse_status(statuses[nodeid], status) if nodeid in statuses else status
            reason = match.groupdict().get("reason")
            if reason:
                reasons.setdefault(nodeid, reason)
            continue

        summary = SUMMARY_LINE.match(line)
        if summary:
            nodeid, status = summary.group("nodeid"), summary.group("status")
            if summary.group("reason"):
                reasons[nodeid] = summary.group("reason")
            if status != "RERUN":
                from_summary[nodeid] = worse_status(from_summary[nodeid], status) if nodeid in from_summary else status
            continue

        timed = DURATION_LINE.match(line)
        if timed:
            nodeid = timed.group("nodeid")
            durations[nodeid] = round(durations.get(nodeid, 0.0) + float(timed.group("seconds")), 3)

    # Without -v only the short summary lists tests; use it as a fallback.
    for nodeid, status in from_summary.items():
        statuses[nodeid] = worse_status(statuses[nodeid], status) if nodeid in statuses else status

    tests: list[TestResult] = []
    for nodeid, status in statuses.items():
        error = reasons.get(nodeid)
        if status in (FAILED, ERROR) and not error:
            error = "Test failed; see the full output"
        tests.append(
            TestResult(name=nodeid, status=status, duration=durations.get(nodeid), error=error, flaky=nodeid in reruns)
        )

    notes = [] if tests else [f"{source}: no pytest results found (run pytest with -v)"]
    return AnalysisResult(tests=tests, errors=0, warnings=0, notes=notes)


def analyze_pytest_output(path: Path) -> AnalysisResult:
    return parse_pytest_text(path.read_text(encoding="utf-8", errors="replace"), source=str(path))
