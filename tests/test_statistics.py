from analyzer import analyze_log


def test_calculates_counts_and_success_rate(tmp_path):
    log = tmp_path / "run.log"
    log.write_text(
        "[2026-10-08 12:00:00] INFO A started\n"
        "[2026-10-08 12:00:01] INFO A PASSED\n"
        "[2026-10-08 12:00:02] INFO B started\n"
        "[2026-10-08 12:00:03] ERROR B FAILED\n"
        "[2026-10-08 12:00:03] ERROR assertion failed\n"
        "[2026-10-08 12:00:04] WARNING retrying\n",
        encoding="utf-8",
    )

    result = analyze_log(log)

    assert (result.total_tests, result.passed, result.failed) == (2, 1, 1)
    assert result.success_rate == 50.0
    assert (result.errors, result.warnings) == (1, 1)


def test_empty_log_has_zero_success_rate(tmp_path):
    log = tmp_path / "empty.log"
    log.write_text("", encoding="utf-8")

    result = analyze_log(log)

    assert result.total_tests == 0
    assert result.success_rate == 0.0
