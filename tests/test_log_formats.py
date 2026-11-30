import pytest

from testlog.log_parser import parse_log_text, parse_timestamp


@pytest.mark.parametrize(
    "value",
    [
        "2026-10-08 12:30:01",
        "2026-10-08T12:30:01",
        "2026-10-08 12:30:01.5",
        "2026-10-08 12:30:01,500",
        "2026-10-08T12:30:01.123456789Z",
        "2026-10-08T14:30:01+0200",
    ],
)
def test_timestamp_formats(value):
    parsed = parse_timestamp(value)
    assert parsed is not None
    assert (parsed.hour, parsed.minute, parsed.second) == (12, 30, 1)


def test_iso_timestamps_milliseconds_and_lowercase_status():
    result = parse_log_text(
        "2026-10-08T12:30:01.250Z INFO TestLogin started\n2026-10-08T12:30:02.750Z INFO TestLogin passed\n"
    )
    assert result.tests[0].status == "PASSED"
    assert result.tests[0].duration == 1.5


def test_python_logging_style_lines():
    result = parse_log_text(
        "2026-10-08 12:30:01,000 - INFO - TestCart started\n"
        "2026-10-08 12:30:03,000 - ERROR - TestCart FAILED\n"
        "2026-10-08 12:30:03,000 - ERROR - Item out of stock\n"
        "2026-10-08 12:30:04,000 - WARN - slow response\n"
    )
    assert result.tests[0].error == "Item out of stock"
    assert result.tests[0].duration == 2.0
    assert (result.errors, result.warnings) == (1, 1)


def test_messages_are_not_mistaken_for_tests():
    result = parse_log_text(
        "[2026-10-08 12:00:00] ERROR Connection failed\n[2026-10-08 12:00:01] ERROR Database ERROR\n"
    )
    assert result.total_tests == 0
    assert result.errors == 2


def test_warns_when_nothing_is_recognised():
    result = parse_log_text("hello\nworld\n", source="app.txt")
    assert result.notes == ["app.txt: no recognisable log lines (2 lines skipped)"]


def test_retried_test_is_counted_once_and_marked_flaky():
    result = parse_log_text(
        "[2026-10-08 12:00:00] ERROR TestUpload FAILED\n"
        "[2026-10-08 12:00:01] ERROR network glitch\n"
        "[2026-10-08 12:00:02] INFO TestUpload PASSED\n"
    )
    assert result.total_tests == 1
    assert result.tests[0].status == "PASSED"
    assert result.tests[0].flaky
