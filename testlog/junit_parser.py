"""Parser for JUnit XML reports (pytest --junitxml, Maven Surefire, Jest, Gradle, ...)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from .models import ERROR, FAILED, PASSED, SKIPPED, XFAIL, AnalysisResult, TestResult

# Surefire and pytest-rerunfailures record earlier failed attempts with these tags.
_RERUN_TAGS = {"flakyFailure", "flakyError", "rerunFailure", "rerunError"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _message(element: ET.Element) -> str | None:
    message = (element.get("message") or "").strip()
    if not message:
        text = (element.text or "").strip()
        message = text.splitlines()[-1].strip() if text else ""
    return message or None


def _seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return round(float(value.replace(",", "")), 3)
    except ValueError:
        return None


def parse_junit_xml(text: str, source: str = "junit xml") -> AnalysisResult:
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f"{source}: invalid JUnit XML ({exc})") from exc

    tests: list[TestResult] = []
    for case in root.iter():
        if _local(case.tag) != "testcase":
            continue
        name = case.get("name", "unnamed")
        classname = case.get("classname")
        full_name = f"{classname}::{name}" if classname else name

        status, error, flaky = PASSED, None, False
        for child in case:
            tag = _local(child.tag)
            if tag == "failure":
                status, error = FAILED, _message(child)
            elif tag == "error":
                status, error = ERROR, _message(child)
            elif tag == "skipped":
                status = XFAIL if child.get("type") == "pytest.xfail" else SKIPPED
                error = _message(child)
            elif tag in _RERUN_TAGS:
                flaky = True
        tests.append(TestResult(full_name, status, _seconds(case.get("time")), error, flaky))

    notes = [] if tests else [f"{source}: no <testcase> elements found"]
    return AnalysisResult(tests=tests, errors=0, warnings=0, notes=notes)


def analyze_junit(path: Path) -> AnalysisResult:
    return parse_junit_xml(path.read_text(encoding="utf-8", errors="replace"), source=str(path))
