"""Data model shared by every parser and report."""

from __future__ import annotations

from dataclasses import dataclass, field

# Exact per-test statuses. Parsers normalise whatever the source uses to these.
PASSED = "PASSED"
FAILED = "FAILED"
ERROR = "ERROR"
SKIPPED = "SKIPPED"
XFAIL = "XFAIL"
XPASS = "XPASS"

STATUSES = (PASSED, FAILED, ERROR, SKIPPED, XFAIL, XPASS)

# Statuses grouped into the three buckets the summary reports.
PASSING = frozenset({PASSED, XPASS})
FAILING = frozenset({FAILED, ERROR})
NOT_RUN = frozenset({SKIPPED, XFAIL})

# When the same test is reported twice (e.g. pytest prints PASSED for the call
# and ERROR for a failing teardown), the more severe status wins.
_SEVERITY = {SKIPPED: 0, XFAIL: 1, PASSED: 2, XPASS: 3, FAILED: 4, ERROR: 5}


def worse_status(first: str, second: str) -> str:
    return first if _SEVERITY.get(first, 0) >= _SEVERITY.get(second, 0) else second


@dataclass
class TestResult:
    __test__ = False  # stop pytest from trying to collect this class

    name: str
    status: str
    duration: float | None = None
    error: str | None = None
    flaky: bool = False


@dataclass
class AnalysisResult:
    tests: list[TestResult]
    errors: int
    warnings: int
    notes: list[str] = field(default_factory=list)

    @property
    def total_tests(self) -> int:
        return len(self.tests)

    @property
    def passed(self) -> int:
        return sum(test.status in PASSING for test in self.tests)

    @property
    def failed(self) -> int:
        return sum(test.status in FAILING for test in self.tests)

    @property
    def skipped(self) -> int:
        return sum(test.status in NOT_RUN for test in self.tests)

    @property
    def success_rate(self) -> float:
        """Share of executed tests that passed; skipped tests are left out."""
        executed = self.passed + self.failed
        return round(self.passed / executed * 100, 1) if executed else 0.0

    @property
    def failed_tests(self) -> list[TestResult]:
        return [test for test in self.tests if test.status in FAILING]

    @property
    def flaky_tests(self) -> list[TestResult]:
        return [test for test in self.tests if test.flaky]

    def slowest(self, count: int) -> list[TestResult]:
        timed = [test for test in self.tests if test.duration]
        return sorted(timed, key=lambda test: test.duration or 0.0, reverse=True)[:count]

    @classmethod
    def merge(cls, results: list[AnalysisResult]) -> AnalysisResult:
        return cls(
            tests=[test for result in results for test in result.tests],
            errors=sum(result.errors for result in results),
            warnings=sum(result.warnings for result in results),
            notes=[note for result in results for note in result.notes],
        )


def mark_flaky(tests: list[TestResult]) -> list[TestResult]:
    """Collapse repeated results for one test (retries) into a single result.

    The last attempt decides the status. A test whose attempts both passed and
    failed is marked flaky.
    """
    by_name: dict[str, list[TestResult]] = {}
    for test in tests:
        by_name.setdefault(test.name, []).append(test)

    merged: list[TestResult] = []
    for attempts in by_name.values():
        final = attempts[-1]
        outcomes = {test.status in FAILING for test in attempts if test.status not in NOT_RUN}
        if len(outcomes) > 1 or any(test.flaky for test in attempts):
            final.flaky = True
        if final.error is None and final.status in FAILING:
            final.error = next((test.error for test in reversed(attempts) if test.error), None)
        merged.append(final)
    return merged
