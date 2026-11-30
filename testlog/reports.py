"""Render analysis results as text, JSON, Markdown, HTML and CSV."""

from __future__ import annotations

import csv
import html
import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .models import AnalysisResult, TestResult

if TYPE_CHECKING:
    from .compare import TestChanges

CSV_FIELDS = ["name", "status", "duration", "error"]
REPORT_FORMATS = ("text", "json", "markdown")


def summary_dict(result: AnalysisResult) -> dict[str, int | float]:
    return {
        "total_tests": result.total_tests,
        "passed": result.passed,
        "failed": result.failed,
        "skipped": result.skipped,
        "errors": result.errors,
        "warnings": result.warnings,
        "success_rate": result.success_rate,
    }


def tests_as_dicts(result: AnalysisResult) -> list[dict[str, Any]]:
    return [asdict(test) for test in result.tests]


def result_payload(result: AnalysisResult) -> dict[str, Any]:
    payload: dict[str, Any] = dict(summary_dict(result))
    payload["tests"] = tests_as_dicts(result)
    if result.notes:
        payload["notes"] = list(result.notes)
    return payload


def _duration(test: TestResult) -> str:
    if test.duration is None:
        return "unknown"
    return f"{test.duration:.1f}s" if test.duration >= 1 else f"{test.duration:.3f}s"


def _top(result: AnalysisResult, count: int) -> list[TestResult]:
    """Slowest tests, shown only when they narrow the list down."""
    return result.slowest(count) if 0 < count < result.total_tests else []


# --- single analysis ------------------------------------------------------


def render_text(result: AnalysisResult, slowest: int = 5) -> str:
    summary = summary_dict(result)
    lines = [
        f"Total tests: {summary['total_tests']}",
        f"Passed: {summary['passed']}",
        f"Failed: {summary['failed']}",
        f"Skipped: {summary['skipped']}",
        f"Errors: {summary['errors']}",
        f"Warnings: {summary['warnings']}",
        f"Success rate: {summary['success_rate']}%",
    ]
    if result.failed_tests:
        lines += ["", "FAILED TESTS", "--------------------------------"]
        for test in result.failed_tests:
            label = test.name if test.status == "FAILED" else f"{test.name} ({test.status})"
            lines += [label, f"Reason: {test.error or 'No error message found'}", f"Duration: {_duration(test)}"]
    if result.flaky_tests:
        lines += ["", "FLAKY TESTS (passed and failed across retries)", "--------------------------------"]
        lines += [f"{test.name} -> {test.status}" for test in result.flaky_tests]
    top = _top(result, slowest)
    if top:
        lines += ["", f"SLOWEST TESTS (top {len(top)})", "--------------------------------"]
        lines += [f"{_duration(test):>10}  {test.name}" for test in top]
    return "\n".join(lines)


def print_summary(result: AnalysisResult, slowest: int = 5) -> None:
    print(render_text(result, slowest))


def _md_cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(result: AnalysisResult, title: str = "Test report", slowest: int = 5) -> str:
    summary = summary_dict(result)
    icon = "✅" if result.failed == 0 else "❌"
    lines = [
        f"## {icon} {title}",
        "",
        "| Total | Passed | Failed | Skipped | Errors | Warnings | Success rate |",
        "|---:|---:|---:|---:|---:|---:|---:|",
        "| {total_tests} | {passed} | {failed} | {skipped} | {errors} | {warnings} | {success_rate}% |".format(
            **summary
        ),
    ]
    if result.failed_tests:
        lines += ["", "### Failed tests", "", "| Test | Status | Reason | Duration |", "|---|---|---|---:|"]
        lines += [
            f"| `{_md_cell(t.name)}` | {t.status} | {_md_cell(t.error or '')} | {_duration(t)} |"
            for t in result.failed_tests
        ]
    if result.flaky_tests:
        lines += ["", "### Flaky tests", ""]
        lines += [f"- `{_md_cell(t.name)}` (final: {t.status})" for t in result.flaky_tests]
    top = _top(result, slowest)
    if top:
        lines += ["", "### Slowest tests", "", "| Test | Duration |", "|---|---:|"]
        lines += [f"| `{_md_cell(t.name)}` | {_duration(t)} |" for t in top]
    return "\n".join(lines) + "\n"


_HTML_STYLE = """
body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:960px;padding:0 1rem;color:#1f2328}
h1{font-size:1.5rem} .cards{display:flex;gap:.75rem;flex-wrap:wrap;margin:1rem 0}
.card{border:1px solid #d0d7de;border-radius:8px;padding:.75rem 1rem;min-width:7rem}
.card b{display:block;font-size:1.4rem} table{border-collapse:collapse;width:100%}
th,td{border-bottom:1px solid #d0d7de;padding:.4rem .5rem;text-align:left;vertical-align:top}
.PASSED,.XPASS{color:#1a7f37} .FAILED,.ERROR{color:#cf222e;font-weight:600} .SKIPPED,.XFAIL{color:#6e7781}
input{padding:.4rem;width:100%;margin:.5rem 0 1rem;box-sizing:border-box}
"""


_FILTER_JS = (
    "for(const r of document.querySelectorAll('tbody tr'))"
    "r.hidden=!r.textContent.toLowerCase().includes(this.value.toLowerCase())"
)


def render_html(result: AnalysisResult, title: str = "Test report") -> str:
    summary = summary_dict(result)
    esc = html.escape
    cards = "".join(
        f'<div class="card">{esc(label)}<b>{value}</b></div>'
        for label, value in (
            ("Total", summary["total_tests"]),
            ("Passed", summary["passed"]),
            ("Failed", summary["failed"]),
            ("Skipped", summary["skipped"]),
            ("Success rate", f"{summary['success_rate']}%"),
        )
    )
    # Failures first, then slowest.
    ordered = sorted(result.tests, key=lambda t: (t.status not in ("FAILED", "ERROR"), -(t.duration or 0)))
    rows = "".join(
        f'<tr><td>{esc(t.name)}</td><td class="{esc(t.status)}">{esc(t.status)}{" (flaky)" if t.flaky else ""}'
        f"</td><td>{_duration(t)}</td><td>{esc(t.error or '')}</td></tr>"
        for t in ordered
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title><style>{_HTML_STYLE}</style></head>
<body><h1>{esc(title)}</h1><div class="cards">{cards}</div>
<input id="filter" placeholder="Filter tests..." oninput="{_FILTER_JS}">
<table><thead><tr><th>Test</th><th>Status</th><th>Duration</th><th>Reason</th></tr></thead><tbody>{rows}</tbody></table>
</body></html>
"""


def render(result: AnalysisResult, fmt: str, slowest: int = 5) -> str:
    if fmt == "json":
        return json.dumps(result_payload(result), indent=2)
    if fmt == "markdown":
        return render_markdown(result, slowest=slowest)
    return render_text(result, slowest)


# --- comparison -----------------------------------------------------------


def render_comparison(deltas: dict[str, int | float], changes: TestChanges, fmt: str) -> str:
    if fmt == "json":
        return json.dumps({"metric_changes": deltas, "tests": changes.as_dict()}, indent=2)

    groups = (
        ("New failures", changes.new_failures),
        ("Fixed", changes.fixed),
        ("Still failing", changes.still_failing),
        ("New tests", changes.added),
        ("Removed tests", changes.removed),
    )
    if fmt == "markdown":
        icon = "❌" if changes.has_regressions else "✅"
        lines = [f"## {icon} Test run comparison", "", "| Metric | Change |", "|---|---:|"]
        lines += [f"| {metric} | {change:+} |" for metric, change in deltas.items()]
        for label, tests in groups:
            if tests:
                lines += ["", f"### {label} ({len(tests)})", ""]
                lines += [f"- `{_md_cell(t.name)}`" + (f": {_md_cell(t.error)}" if t.error else "") for t in tests]
        return "\n".join(lines) + "\n"

    lines = ["Metric changes (after - before):"]
    lines += [f"{metric}: {change:+}" for metric, change in deltas.items()]
    for label, tests in groups:
        if tests:
            lines += ["", f"{label.upper()} ({len(tests)})"]
            lines += [f"  {t.name}" + (f"  ({t.error})" if t.error and label != "Fixed" else "") for t in tests]
    return "\n".join(lines)


# --- files ----------------------------------------------------------------


def write_reports(result: AnalysisResult, output_dir: Path) -> tuple[Path, Path]:
    """Write summary.json, results.csv, report.md and report.html.

    Returns the JSON and CSV paths.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "summary.json"
    csv_path = output_dir / "results.csv"

    json_path.write_text(json.dumps(result_payload(result), indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(tests_as_dicts(result))
    (output_dir / "report.md").write_text(render_markdown(result), encoding="utf-8")
    (output_dir / "report.html").write_text(render_html(result), encoding="utf-8")
    return json_path, csv_path


def write_github_summary(markdown: str) -> Path | None:
    """Append Markdown to the GitHub Actions job summary, when running in Actions."""
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if not target:
        return None
    path = Path(target)
    with path.open("a", encoding="utf-8") as summary_file:
        summary_file.write(markdown + "\n")
    return path
