"""Compare runs: metric deltas, per-test changes and flaky tests."""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import FAILING, NOT_RUN, AnalysisResult, TestResult
from .reports import summary_dict

METRICS = ("total_tests", "passed", "failed", "skipped", "errors", "warnings", "success_rate")


def compare_results(before: AnalysisResult, after: AnalysisResult) -> dict[str, int | float]:
    """Return after-minus-before changes for key test metrics."""
    old = summary_dict(before)
    new = summary_dict(after)
    changes: dict[str, int | float] = {}
    for key in METRICS:
        delta = new[key] - old[key]
        changes[key] = round(delta, 1) if isinstance(delta, float) else delta
    return changes


def _final_by_name(result: AnalysisResult) -> dict[str, TestResult]:
    """Last result per test name (later files and retries win)."""
    return {test.name: test for test in result.tests}


@dataclass
class TestChanges:
    __test__ = False

    new_failures: list[TestResult] = field(default_factory=list)
    fixed: list[TestResult] = field(default_factory=list)
    still_failing: list[TestResult] = field(default_factory=list)
    added: list[TestResult] = field(default_factory=list)
    removed: list[TestResult] = field(default_factory=list)

    @property
    def has_regressions(self) -> bool:
        return bool(self.new_failures)

    def as_dict(self) -> dict[str, list[str]]:
        return {
            "new_failures": [test.name for test in self.new_failures],
            "fixed": [test.name for test in self.fixed],
            "still_failing": [test.name for test in self.still_failing],
            "added": [test.name for test in self.added],
            "removed": [test.name for test in self.removed],
        }


def compare_tests(before: AnalysisResult, after: AnalysisResult) -> TestChanges:
    old = _final_by_name(before)
    new = _final_by_name(after)
    changes = TestChanges()

    for name, test in new.items():
        previous = old.get(name)
        failing_now = test.status in FAILING
        if previous is None:
            changes.added.append(test)
            if failing_now:
                changes.new_failures.append(test)
            continue
        failing_before = previous.status in FAILING
        if failing_now and failing_before:
            changes.still_failing.append(test)
        elif failing_now:
            changes.new_failures.append(test)
        elif failing_before and test.status not in NOT_RUN:
            changes.fixed.append(test)

    changes.removed = [test for name, test in old.items() if name not in new]
    return changes


def find_flaky(runs: list[AnalysisResult]) -> dict[str, list[str]]:
    """Tests that passed in some runs and failed in others (or were retried).

    Returns test name -> the status seen in each run ("-" when absent).
    """
    finals = [_final_by_name(run) for run in runs]
    names = sorted({name for final in finals for name in final})
    flaky: dict[str, list[str]] = {}
    for name in names:
        history = [final[name].status if name in final else "-" for final in finals]
        outcomes = {
            final[name].status in FAILING for final in finals if name in final and final[name].status not in NOT_RUN
        }
        if len(outcomes) > 1 or any(final[name].flaky for final in finals if name in final):
            flaky[name] = history
    return flaky
