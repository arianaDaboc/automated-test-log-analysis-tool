from pathlib import Path

import pytest

from testlog.junit_parser import parse_junit_xml
from testlog.loader import analyze_file

DATA = Path(__file__).parent / "data"


def test_pytest_junit_report():
    result = analyze_file(DATA / "pytest_junit.xml")
    by_name = {test.name: test for test in result.tests}

    assert result.total_tests == 8
    assert by_name["test_x::test_p[a b]"].status == "FAILED"
    assert by_name["test_x::test_p[a b]"].error == "assert False"
    assert by_name["test_x::test_p[a b]"].duration == 0.001
    assert by_name["test_x::test_err"].status == "ERROR"
    assert by_name["test_x::test_xf"].status == "XFAIL"
    assert by_name["test_x::test_skipif"].status == "SKIPPED"


def test_surefire_report_with_flaky_test():
    result = analyze_file(DATA / "surefire.xml")
    by_name = {test.name.split("::")[-1]: test for test in result.tests}

    assert (result.passed, result.failed, result.skipped) == (2, 1, 1)
    assert by_name["appliesDiscount"].error == "expected: <90> but was: <100>"
    assert by_name["checksOut"].flaky
    assert by_name["appliesDiscount"].duration == 0.25


def test_invalid_xml_is_reported_clearly():
    with pytest.raises(ValueError, match="invalid JUnit XML"):
        parse_junit_xml("<testsuite><testcase", source="broken.xml")
