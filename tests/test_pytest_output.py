from pathlib import Path

from testlog.loader import analyze_file
from testlog.pytest_parser import parse_pytest_text

DATA = Path(__file__).parent / "data"


def statuses(result):
    return {test.name: test.status for test in result.tests}


def test_verbose_output_keeps_every_status():
    result = analyze_file(DATA / "pytest_verbose.txt")

    assert statuses(result) == {
        "test_x.py::test_ok": "PASSED",
        "test_x.py::test_skip": "SKIPPED",
        "test_x.py::test_err": "ERROR",
        "test_x.py::test_p[a b]": "FAILED",
        "test_x.py::test_xf": "XFAIL",
        "test_x.py::test_td": "ERROR",  # PASSED call + ERROR teardown -> ERROR
        "test_x.py::test_skipif": "SKIPPED",
        "test_x.py::test_xp": "XPASS",
    }
    assert (result.passed, result.failed, result.skipped) == (2, 3, 3)
    assert result.success_rate == 40.0


def test_failure_reasons_come_from_short_summary():
    result = analyze_file(DATA / "pytest_verbose.txt")
    by_name = {test.name: test for test in result.tests}

    assert by_name["test_x.py::test_p[a b]"].error == "assert False"
    assert by_name["test_x.py::test_err"].error == "RuntimeError: setup"
    assert by_name["test_x.py::test_skipif"].error == "no db"


def test_xdist_reruns_and_durations():
    text = (
        "[gw0] [ 50%] PASSED tests/test_a.py::test_one\n"
        "[gw1] [ 75%] RERUN tests/test_a.py::test_two\n"
        "[gw1] [100%] PASSED tests/test_a.py::test_two\n"
        "========================= slowest durations =========================\n"
        "1.20s call     tests/test_a.py::test_two\n"
        "0.30s setup    tests/test_a.py::test_two\n"
    )
    result = parse_pytest_text(text)
    two = next(test for test in result.tests if test.name.endswith("test_two"))

    assert result.total_tests == 2
    assert two.flaky and two.status == "PASSED"
    assert two.duration == 1.5


def test_quiet_output_falls_back_to_short_summary():
    text = "..F\nFAILED tests/test_a.py::test_bad - ValueError: nope\n==== 1 failed, 2 passed in 0.1s ====\n"
    result = parse_pytest_text(text)

    assert [(t.name, t.status, t.error) for t in result.tests] == [
        ("tests/test_a.py::test_bad", "FAILED", "ValueError: nope")
    ]
