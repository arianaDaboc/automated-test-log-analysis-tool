
# Automated Test & Log Analysis Tool

`testlog` is a Python command-line tool that **runs test suites, parses their results and turns them into readable reports**, so failures are faster to find and two runs are easy to compare.

[![Watch the testlog demo](docs/demo-preview.svg)](https://arianadaboc.github.io/automated-test-log-analysis-tool/demo.html)

<p align="center">
  <a href="https://arianadaboc.github.io/automated-test-log-analysis-tool/demo.html"><b>Watch the demo</b></a> (70 s, plays in the browser)
  &nbsp;·&nbsp;
  <a href="#quick-start"><b>Quick start</b></a>
  &nbsp;·&nbsp;
  <a href="#commands"><b>Commands</b></a>
</p>

_A 70-second tour: run a pytest suite, see why a test failed, compare two runs, and find a flaky test from the saved history._

## Features

- **Reads three kinds of input**, detected automatically:
  - timestamped log files (`[2026-10-08 12:30:01] INFO TestLogin PASSED`, ISO timestamps, milliseconds, Python `logging` style)
  - pytest console output (`-v` lists every test; `-rA`, `--durations`, pytest-xdist and pytest-rerunfailures are understood too)
  - **JUnit XML** from pytest, Maven Surefire, Gradle, Jest, … so it works for any language
- **Reports** passed / failed / skipped tests, failure reasons, durations, the slowest tests and the success rate
- **Exports** JSON, CSV, Markdown and a self-contained HTML report; can write the GitHub Actions job summary
- **Compares** two runs test by test: new failures, fixed tests, tests still failing, added and removed tests
- **Finds flaky tests**: retried tests in one run, or tests that pass and fail across several runs
- **Runs** a test command and keeps its raw output, a JUnit XML report, a normalised log and the reports in one folder
- Standard library only at runtime

## Install

```bash
git clone https://github.com/arianaDaboc/automated-test-log-analysis-tool.git
cd automated-test-log-analysis-tool
python -m pip install .
```

Requires Python 3.10 or newer; there are no runtime dependencies. This installs the `testlog` command. Without installing, `python main.py ...` and `python -m testlog ...` work the same way from the project folder.

## Quick start

```bash
testlog analyze sample.log
```

```text
Total tests: 2
Passed: 1
Failed: 1
Skipped: 0
Errors: 1
Warnings: 1
Success rate: 50.0%

FAILED TESTS
--------------------------------
TestPayment
Reason: Connection timeout
Duration: 1.0s
```

## Commands

| Command | What it does |
|---|---|
| `testlog analyze <path>` | Analyses one file (log, pytest output or JUnit XML) or a whole directory |
| `testlog compare <before> <after>` | Compares two runs and lists which tests changed |
| `testlog run [--output DIR] -- <command>` | Runs a command, saves its output and analyses the result |
| `testlog flaky [<run> <run> ...]` | Lists tests that passed in some runs and failed in others (from the saved history when no runs are given) |
| `testlog history` | Shows saved runs and the slowest tests on average |

Common options:

| Option | Commands | Meaning |
|---|---|---|
| `--format text\|json\|markdown` | all | How the result is printed (`flaky`: text or json) |
| `--output DIR` | analyze, run | Write `summary.json`, `results.csv`, `report.md` and `report.html` (`analyze` writes nothing unless you ask) |
| `--slowest N` | analyze, run | Show the N slowest tests (default 5, `0` hides them) |
| `--github-summary` | analyze, compare, run | Append a Markdown report to the GitHub Actions job summary |
| `--input-format auto\|log\|pytest\|junit` | analyze, compare, flaky | Force an input type instead of detecting it |
| `--fail-on-failures` | analyze | Exit with code 1 if any test failed |
| `--fail-on-regression` | compare | Exit with code 1 if any test newly fails |
| `--save-history` | analyze, run | Append the run to the history file (nothing is saved without it) |
| `--history-file FILE` | analyze, run, flaky, history | History file to use (default `$TESTLOG_HISTORY` or `.testlog/history.jsonl`) |
| `--last N` | flaky, history | Use only the last N saved runs (defaults: 20 for flaky, 10 for history) |
| `--timeout SECONDS` | run | Stop the command after this long (exit code 124) |

### Run a test suite and analyse it

```bash
testlog run --output runs/smoke -- python -m pytest tests
```

For pytest, `testlog` adds `--junitxml` automatically (unless you already pass it), so durations and failure messages come straight from pytest. Any other command is recorded as a single pass/fail result. The exit code is the command's own exit code.

The output folder contains `command_output.txt`, `junit.xml`, `test_run.log`, `run.json` and the reports. Analysing or comparing a run folder reads only its `junit.xml`, so tests are never counted twice.

### Compare two runs

```bash
testlog compare runs/before runs/after
```

```text
Metric changes (after - before):
total_tests: +0
passed: +1
failed: -1
skipped: +0
errors: +0
warnings: +0
success_rate: +33.4

FIXED (1)
  test_cart.py::test_discount

STILL FAILING (1)
  test_cart.py::test_checkout  (TimeoutError: payment service)
```

Add `--fail-on-regression` in CI to stop a pipeline when a test that used to pass starts failing.

### Find flaky tests

```bash
testlog flaky runs/monday runs/tuesday runs/wednesday
```

```text
Flaky tests across 3 runs (1):
  test_upload.py::test_large_file: PASSED FAILED PASSED
```

### Keep a history of runs

Add `--save-history` to `analyze` or `run` and each run is appended to `.testlog/history.jsonl`:

```bash
testlog run --save-history -- python -m pytest
testlog analyze reports/junit.xml --save-history
```

Then, without passing any files:

```bash
testlog flaky              # tests that passed and failed across the last 20 saved runs
testlog history            # the last 10 runs and the slowest tests on average
```

```text
Last 3 runs:
  when (UTC)                tests passed failed    rate  source
  2026-11-28T09:12:40+00:00    42     42      0  100.0%  python -m pytest
  2026-11-29T09:10:05+00:00    42     41      1   97.6%  python -m pytest
  2026-11-30T09:11:51+00:00    43     43      0  100.0%  python -m pytest

Slowest tests on average (top 2):
     4.210s avg     5.020s max    3 runs  tests/test_export.py::test_large_report
     1.870s avg     2.400s max    3 runs  tests/test_api.py::test_login
```

The history is plain JSON Lines: one line per run with its time (UTC), source, summary and every test's status and duration. It is safe to append to, easy to inspect, and damaged lines are skipped. Use `--history-file` or the `TESTLOG_HISTORY` variable to keep it elsewhere, for example in a CI cache.

### Use it in GitHub Actions

```yaml
- run: python -m pytest --junitxml=junit.xml
- if: always()
  run: testlog analyze junit.xml --github-summary
```

The summary table, failed tests and slowest tests then appear on the workflow run page. This repository's own CI does exactly that.

## Input formats

**Timestamped logs.** One entry per line: a timestamp (in brackets or bare ISO), a level, then the message.

```text
[2026-10-08 12:30:01] INFO TestLogin started
[2026-10-08 12:30:02] INFO TestLogin PASSED
2026-10-08T12:30:03.250Z INFO TestPayment started
2026-10-08 12:30:04,120 - ERROR - TestPayment FAILED
2026-10-08 12:30:04,120 - ERROR - Connection timeout
```

- A test finishes with `PASSED`, `FAILED`, `SKIPPED`, `XFAIL` or `XPASS` (also `PASS`, `FAIL`, `SKIP`). Lower-case statuses count only for a test that has a `started` line, so messages like `ERROR Connection failed` are not mistaken for tests.
- The duration is the time between `started` and the result.
- The first `ERROR` line after a failure becomes its reason.
- A test reported more than once (retries) counts once, with its last result; if it both failed and passed it is marked flaky.
- If nothing in a file is recognised, `testlog` prints a warning instead of silently reporting 0 tests.

**pytest output** is recognised when a file contains pytest result lines, for example a saved `pytest -v` run.

**JUnit XML** is recognised by the `.xml` extension or an XML header. Test names are `classname::name`.

When a directory is analysed, its `.log` and `.xml` files are read, plus `.txt` files that contain pytest output.

## How results are counted

| Bucket | Statuses |
|---|---|
| Passed | `PASSED`, `XPASS` |
| Failed | `FAILED`, `ERROR` (setup/teardown errors) |
| Skipped | `SKIPPED`, `XFAIL` |

The success rate is passed ÷ (passed + failed); skipped tests are left out. `Errors` and `Warnings` count `ERROR` and `WARNING` lines in timestamped logs.

## Use it from Python

```python
from pathlib import Path
from testlog import analyze_path, compare_tests

result = analyze_path(Path("reports/junit.xml"))
print(result.success_rate, [t.name for t in result.failed_tests])
```

## Project structure

```text
testlog/
  cli.py            command-line interface (analyze / compare / run / flaky)
  models.py         TestResult, AnalysisResult and status buckets
  log_parser.py     timestamped logs
  pytest_parser.py  pytest console output
  junit_parser.py   JUnit XML
  loader.py         input detection and directory handling
  compare.py        run comparison and flaky detection
  history.py        saved run history (JSON Lines)
  reports.py        text, JSON, CSV, Markdown and HTML output
  runner.py         runs commands and stores their output
main.py             runs the CLI from a source checkout
sample.log          example log for trying the tool
tests/              pytest suite, with sample pytest and JUnit files in tests/data
```

## Development

```bash
python -m pip install -r requirements-dev.txt   # editable install with pytest, coverage, ruff, mypy
python -m pytest --cov=testlog
ruff check . && ruff format --check .
mypy
```

GitHub Actions runs lint and type checks, and the test suite on Python 3.10, 3.11, 3.12 and 3.13, on every push and pull request.
