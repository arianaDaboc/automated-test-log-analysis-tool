"""Parser for timestamped, levelled log files.

Accepted line shapes (brackets, separators and case are flexible)::

    [2026-10-08 12:30:01] INFO TestLogin started
    2026-10-08T12:30:02.250Z INFO TestLogin PASSED
    2026-10-08 12:30:04,120 - ERROR - Connection timeout
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .models import ERROR, FAILED, PASSED, SKIPPED, AnalysisResult, TestResult, mark_flaky

_LEVELS = r"DEBUG|INFO|NOTICE|WARN|WARNING|ERROR|CRITICAL|FATAL"
_ISO_TIMESTAMP = r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"

# Bracketed timestamp of any shape, or a bare ISO-like timestamp.
LOG_LINE = re.compile(
    rf"^(?:\[(?P<bracketed>[^\]]+)\]|(?P<bare>{_ISO_TIMESTAMP}))"
    rf"\s*(?:[-|:]\s*)?\[?(?P<level>{_LEVELS})\]?\b\s*(?:[-|:]\s+)?(?P<message>.*)$",
    re.IGNORECASE,
)
TEST_START = re.compile(r"^(?P<name>\S+)\s+started\b", re.IGNORECASE)
TEST_FINISH = re.compile(
    r"^(?P<name>\S+)\s+(?P<status>PASSED|PASS|FAILED|FAIL|SKIPPED|SKIP|XFAIL|XPASS|ERROR)$",
    re.IGNORECASE,
)

_STATUS_ALIASES = {
    "PASS": PASSED,
    "FAIL": FAILED,
    "SKIP": SKIPPED,
}
_LEVEL_ALIASES = {"WARN": "WARNING", "CRITICAL": "ERROR", "FATAL": "ERROR"}


def parse_timestamp(value: str) -> datetime | None:
    """Parse ISO-style timestamps with optional fraction and timezone."""
    text = value.strip().replace(",", ".")
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    # Python 3.10's fromisoformat only accepts 3 or 6 fractional digits.
    text = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], text, count=1)
    # ...and needs a colon in the UTC offset.
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    # Mixing aware and naive values would break subtraction; compare as naive UTC.
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _duration(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None:
        return None
    return round((end - start).total_seconds(), 3)


def parse_log_text(text: str, source: str = "log") -> AnalysisResult:
    """Parse log text, returning test outcomes and diagnostic counts."""
    starts: dict[str, datetime | None] = {}
    results: list[TestResult] = []
    levels: Counter[str] = Counter()
    last_failed_test: TestResult | None = None
    recognised = 0
    non_blank = 0

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        non_blank += 1
        match = LOG_LINE.match(line)
        if not match:
            continue
        recognised += 1

        timestamp = parse_timestamp(match.group("bracketed") or match.group("bare") or "")
        level = match.group("level").upper()
        level = _LEVEL_ALIASES.get(level, level)
        message = match.group("message").strip()

        started = TEST_START.match(message)
        if started:
            starts[started.group("name")] = timestamp
            last_failed_test = None
            continue

        finished = TEST_FINISH.match(message)
        if finished:
            name = finished.group("name")
            raw_status = finished.group("status")
            status = _STATUS_ALIASES.get(raw_status.upper(), raw_status.upper())
            known = name in starts or "::" in name
            # "Connection failed" or "Connection ERROR" are messages, not tests:
            # lower-case statuses and ERROR only count for a known test.
            if known or (raw_status.isupper() and status != ERROR):
                result = TestResult(name=name, status=status, duration=_duration(starts.get(name), timestamp))
                results.append(result)
                last_failed_test = result if status in (FAILED, ERROR) else None
                continue

        if level == "ERROR":
            levels[level] += 1
            if last_failed_test and last_failed_test.error is None:
                last_failed_test.error = message
        elif level == "WARNING":
            levels[level] += 1

    notes: list[str] = []
    if non_blank and not recognised:
        notes.append(f"{source}: no recognisable log lines ({non_blank} lines skipped)")
    elif recognised and not results:
        notes.append(f"{source}: log lines found but no test results")

    return AnalysisResult(tests=mark_flaky(results), errors=levels["ERROR"], warnings=levels["WARNING"], notes=notes)


def analyze_log(path: Path) -> AnalysisResult:
    """Parse a timestamped log file."""
    return parse_log_text(path.read_text(encoding="utf-8", errors="replace"), source=str(path))
