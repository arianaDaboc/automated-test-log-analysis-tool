from testlog.compare import compare_results, compare_tests, find_flaky
from testlog.models import AnalysisResult, TestResult


def run(**statuses):
    return AnalysisResult([TestResult(name, status) for name, status in statuses.items()], errors=0, warnings=0)


def test_per_test_changes():
    before = run(a="PASSED", b="FAILED", c="FAILED", gone="PASSED")
    after = run(a="FAILED", b="PASSED", c="ERROR", new_ok="PASSED", new_bad="FAILED")

    changes = compare_tests(before, after)

    assert changes.as_dict() == {
        "new_failures": ["a", "new_bad"],
        "fixed": ["b"],
        "still_failing": ["c"],
        "added": ["new_ok", "new_bad"],
        "removed": ["gone"],
    }
    assert changes.has_regressions


def test_skipped_is_not_fixed():
    assert compare_tests(run(a="FAILED"), run(a="SKIPPED")).fixed == []


def test_success_rate_delta_is_rounded():
    deltas = compare_results(run(a="PASSED", b="FAILED", c="FAILED"), run(a="PASSED", b="PASSED", c="FAILED"))
    assert deltas["success_rate"] == 33.4


def test_find_flaky_across_runs():
    runs = [run(a="PASSED", b="FAILED"), run(a="FAILED", b="FAILED"), run(a="PASSED", c="PASSED")]
    assert find_flaky(runs) == {"a": ["PASSED", "FAILED", "PASSED"]}
