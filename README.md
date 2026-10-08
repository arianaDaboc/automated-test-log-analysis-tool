# Automated Test & Log Analysis Tool

A Python tool that runs test commands, analyzes their output, and generates reports to make failures easier to investigate.

## Features

- Runs a test command and saves its raw output and an analyzable log.
- Parses individual pytest results when run with verbose output (`-v`).
- Reports passed and failed tests, error messages, and run statistics.
- Analyzes log files or directories and compares two runs.
- Exports summaries and per-test results to JSON and CSV.

## Development steps

1. Parse `INFO`, `WARNING`, and `ERROR` log entries and test statuses.
2. Represent test results with a name, status, duration, and failure reason.
3. Export JSON and CSV reports.
4. Add automated tests for parsing, statistics, exports, and the runner.
5. Add CLI commands for analysis, comparison, and running test commands.
6. Configure GitHub Actions to run the test suite automatically.

## Technologies

Python 3, `argparse`, `subprocess`, `json`, `csv`, regular expressions, `pytest`, and GitHub Actions. The application has no runtime dependencies; `pytest` is used for development and CI.

## Run the test runner

```powershell
python main.py run --output runs/smoke -- python -m pytest tests -v
```

The output directory contains the normalized log, original command output, JSON/CSV reports, and run metadata.

## Verification

The project includes 9 automated tests. GitHub Actions is configured to run them on each push and pull request.

## Portfolio summary

A Python test automation and log analysis tool featuring a command runner, log parser, CLI, JSON/CSV reporting, automated tests, and a GitHub Actions workflow.
