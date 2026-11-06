# Automated Test & Log Analysis Tool

[![Tests](https://github.com/arianaDaboc/automated-test-log-analysis-tool/actions/workflows/tests.yml/badge.svg)](https://github.com/arianaDaboc/automated-test-log-analysis-tool/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![No runtime dependencies](https://img.shields.io/badge/runtime%20deps-none-brightgreen)

A Python command-line tool that **runs test commands, parses their logs and turns them into readable reports**, so failures are faster to find and two runs are easy to compare.

## Features

- **Run** a test command and save its raw output, a normalised log and the reports in one folder
- **Parse** `INFO`, `WARNING` and `ERROR` log entries and individual pytest results (`-v` output)
- **Report** passed / failed tests, failure reasons, durations and the overall success rate
- **Export** summaries and per-test results to **JSON** and **CSV**
- **Compare** two runs and show what changed
- Standard library only at runtime; `pytest` is used for development and CI

## Quick start

```bash
git clone https://github.com/arianaDaboc/automated-test-log-analysis-tool.git
cd automated-test-log-analysis-tool
python main.py analyze sample.log
```

Output:

```text
Total tests: 2
Passed: 1
Failed: 1
Errors: 1
Warnings: 1
Success rate: 50.0%

FAILED TESTS
--------------------------------
TestPayment
Reason: Connection timeout
Duration: 1.0s

Reports written: reports/summary.json, reports/results.csv
```

## Usage

The tool has three commands:

| Command | What it does |
|---|---|
| `analyze <path> [--output DIR]` | Analyses one log file or a whole directory of logs |
| `compare <before> <after>` | Compares two directories of logs and prints the metric changes |
| `run --output DIR -- <command>` | Runs a command, saves its log and analyses the result |

### Run a test suite and analyse it

```bash
python main.py run --output runs/smoke -- python -m pytest tests -v
```

The output folder contains the normalised log, the original command output, the JSON/CSV reports and the run metadata.

### Compare two runs

```bash
python main.py compare runs/before runs/after
```

```text
Metric changes (after - before):
total_tests: +0
passed: +1
failed: -1
errors: +0
warnings: +0
success_rate: +50.0
```

## Log format

Lines are expected in this shape:

```text
[2026-10-08 12:30:01] INFO TestLogin started
[2026-10-08 12:30:02] INFO TestLogin PASSED
[2026-10-08 12:30:04] ERROR TestPayment FAILED
[2026-10-08 12:30:04] ERROR Connection timeout
```

Verbose pytest output (`python -m pytest -v`) is recognised as well.

## Project structure

```text
main.py          CLI entry point (analyze / compare / run)
analyzer.py      log parsing, statistics and JSON/CSV export
runner.py        runs commands and stores their output
sample.log       example log for trying the tool
tests/           pytest suite (parser, statistics, export, runner, offline)
.github/workflows/tests.yml   CI workflow
```

## Testing and CI

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The project has 9 automated tests. GitHub Actions runs them on every push and pull request.

## How it was built

1. Parse `INFO`, `WARNING` and `ERROR` entries and test statuses.
2. Model each test result with a name, status, duration and failure reason.
3. Export JSON and CSV reports.
4. Add tests for parsing, statistics, exports and the runner.
5. Add CLI commands for analysing, comparing and running tests.
6. Run the test suite automatically with GitHub Actions.
