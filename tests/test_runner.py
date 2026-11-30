import sys

from testlog import run_command


def test_runner_parses_verbose_pytest_output(tmp_path):
    output = tmp_path / "run"
    fake_pytest_output = (
        "tests/test_example.py::test_ok PASSED [ 50%]\n"
        "tests/test_example.py::test_bad FAILED [100%]\n"
        "================================ short test summary info ================================\n"
        "FAILED tests/test_example.py::test_bad - AssertionError: expected 1\n"
    )
    command = [sys.executable, "-c", f"print({fake_pytest_output!r}); raise SystemExit(1)"]

    result, exit_code, _, log_path = run_command(command, output)

    assert exit_code == 1
    assert result.total_tests == 2
    assert result.passed == 1
    assert result.failed == 1
    assert result.tests[1].error == "AssertionError: expected 1"
    assert log_path.is_file()
    assert (output / "command_output.txt").is_file()
    assert (output / "summary.json").is_file()


def test_runner_records_command_failure(tmp_path):
    command = [sys.executable, "-c", "import sys; print('boom'); sys.exit(3)"]

    result, exit_code, _, _ = run_command(command, tmp_path / "failed")

    assert exit_code == 3
    assert result.total_tests == 1
    assert result.failed == 1
    assert result.tests[0].error == "boom"
