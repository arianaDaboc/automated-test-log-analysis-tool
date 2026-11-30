from testlog import TestResult as ParsedTestResult
from testlog import analyze_log


def test_extracts_test_result_duration_and_failure_reason(tmp_path):
    log = tmp_path / "run.log"
    log.write_text(
        "[2026-10-08 12:30:03] INFO TestPayment started\n"
        "[2026-10-08 12:30:04] ERROR TestPayment FAILED\n"
        "[2026-10-08 12:30:04] ERROR Connection timeout\n",
        encoding="utf-8",
    )

    result = analyze_log(log)

    assert result.tests == [ParsedTestResult("TestPayment", "FAILED", 1.0, "Connection timeout")]
    assert result.errors == 1


def test_ignores_malformed_lines_and_handles_missing_test_start(tmp_path):
    log = tmp_path / "run.log"
    log.write_text("not a log line\n[2026-10-08 12:30:04] INFO QuickTest PASSED\n", encoding="utf-8")

    result = analyze_log(log)

    assert result.total_tests == 1
    assert result.tests[0].duration is None
