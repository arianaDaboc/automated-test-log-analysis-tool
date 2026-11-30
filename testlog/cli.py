"""Command-line interface: testlog analyze | compare | run | flaky | history."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .compare import compare_results, compare_tests, find_flaky
from .history import DEFAULT_HISTORY, append_run, load_runs, slowest_on_average
from .loader import INPUT_FORMATS, analyze_path
from .models import AnalysisResult
from .reports import (
    REPORT_FORMATS,
    render,
    render_comparison,
    render_markdown,
    write_github_summary,
    write_reports,
)
from .reports import summary_dict as summary_of
from .runner import run_command

EXIT_OK = 0
EXIT_TESTS_FAILED = 1
EXIT_USAGE = 2


def _add_output_options(parser: argparse.ArgumentParser, slowest: bool = True) -> None:
    parser.add_argument(
        "--format", choices=REPORT_FORMATS, default="text", help="How to print the result (default: text)."
    )
    parser.add_argument(
        "--github-summary",
        action="store_true",
        help="Also append a Markdown report to the GitHub Actions job summary ($GITHUB_STEP_SUMMARY).",
    )
    if slowest:
        parser.add_argument(
            "--slowest", type=int, default=5, metavar="N", help="Show the N slowest tests (0 to hide, default 5)."
        )


def _history_default() -> Path:
    return Path(os.environ.get("TESTLOG_HISTORY") or DEFAULT_HISTORY)


def _add_history_file_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--history-file",
        type=Path,
        default=None,
        metavar="FILE",
        help=f"Run history file (default: $TESTLOG_HISTORY or {DEFAULT_HISTORY}).",
    )


def _add_save_history_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--save-history",
        action="store_true",
        help="Append this run's results to the run history file (nothing is saved without this flag).",
    )
    _add_history_file_option(parser)


def _add_input_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--input-format",
        choices=INPUT_FORMATS,
        default="auto",
        help="Input type; auto detects timestamped logs, pytest output and JUnit XML (default: auto).",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="testlog", description="Run test suites, parse their logs and turn them into readable reports."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    analyze = commands.add_parser("analyze", help="Analyze a log / JUnit XML / pytest output file, or a directory.")
    analyze.add_argument("path", type=Path)
    analyze.add_argument(
        "--output", type=Path, help="Write summary.json, results.csv, report.md and report.html to this directory."
    )
    analyze.add_argument("--fail-on-failures", action="store_true", help="Exit with code 1 if any test failed.")
    _add_input_option(analyze)
    _add_output_options(analyze)
    _add_save_history_option(analyze)

    compare = commands.add_parser("compare", help="Compare two runs and show which tests changed.")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    compare.add_argument("--fail-on-regression", action="store_true", help="Exit with code 1 if any test newly fails.")
    _add_input_option(compare)
    _add_output_options(compare, slowest=False)

    run = commands.add_parser("run", help="Run a command, save its output and analyze the result.")
    run.add_argument("--output", type=Path, default=Path("runs/latest"), help="Run output directory.")
    run.add_argument("--timeout", type=float, metavar="SECONDS", help="Stop the command after this many seconds.")
    _add_output_options(run)
    _add_save_history_option(run)
    run.add_argument("command_line", nargs=argparse.REMAINDER, help="Command to execute after --.")

    flaky = commands.add_parser("flaky", help="Find tests that pass in some runs and fail in others.")
    flaky.add_argument(
        "runs",
        type=Path,
        nargs="*",
        help="Two or more runs (files or directories), oldest first. Without any, the run history is used.",
    )
    flaky.add_argument("--last", type=int, default=20, metavar="N", help="History: use the last N runs (default 20).")
    _add_input_option(flaky)
    _add_history_file_option(flaky)
    flaky.add_argument("--format", choices=("text", "json"), default="text")

    history = commands.add_parser("history", help="Show saved runs and the slowest tests on average.")
    history.add_argument("--last", type=int, default=10, metavar="N", help="Show the last N runs (default 10).")
    history.add_argument(
        "--slowest", type=int, default=5, metavar="N", help="Slowest tests on average (0 to hide, default 5)."
    )
    _add_history_file_option(history)
    history.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def _history_file(args: argparse.Namespace) -> Path:
    return args.history_file or _history_default()


def _save_history(args: argparse.Namespace, result: AnalysisResult, source: str, exit_code: int | None = None) -> None:
    if args.save_history:
        path = _history_file(args)
        append_run(result, path, source, exit_code)
        print(f"Run saved to history: {path}", file=sys.stderr)


def _warn(result: AnalysisResult) -> None:
    for note in result.notes:
        print(f"Warning: {note}", file=sys.stderr)


def _analyze(args: argparse.Namespace) -> int:
    result = analyze_path(args.path, args.input_format)
    _warn(result)
    print(render(result, args.format, args.slowest))
    if args.output:
        json_path, csv_path = write_reports(result, args.output)
        print(
            f"\nReports written to {args.output}: {json_path.name}, {csv_path.name}, report.md, report.html",
            file=sys.stderr if args.format == "json" else sys.stdout,
        )
    if args.github_summary:
        write_github_summary(render_markdown(result, title=f"Test report: {args.path}", slowest=args.slowest))
    _save_history(args, result, str(args.path))
    return EXIT_TESTS_FAILED if args.fail_on_failures and result.failed else EXIT_OK


def _run(args: argparse.Namespace) -> int:
    command = list(args.command_line)
    if command and command[0] == "--":
        command = command[1:]
    outcome = run_command(command, args.output, timeout=args.timeout)
    print(render(outcome.result, args.format, args.slowest))
    if args.format != "json":
        print(f"\nRun duration: {outcome.elapsed:.3f}s")
        print(f"Saved to {args.output}: command output, test_run.log, junit.xml and reports")
    if args.github_summary:
        title = f"Test run: {' '.join(command)}"
        write_github_summary(render_markdown(outcome.result, title=title, slowest=args.slowest))
    _save_history(args, outcome.result, " ".join(command), outcome.exit_code)
    return outcome.exit_code


def _compare(args: argparse.Namespace) -> int:
    before = analyze_path(args.before, args.input_format)
    after = analyze_path(args.after, args.input_format)
    _warn(before)
    _warn(after)
    deltas = compare_results(before, after)
    changes = compare_tests(before, after)
    print(render_comparison(deltas, changes, args.format))
    if args.github_summary:
        write_github_summary(render_comparison(deltas, changes, "markdown"))
    return EXIT_TESTS_FAILED if args.fail_on_regression and changes.has_regressions else EXIT_OK


def _flaky(args: argparse.Namespace) -> int:
    if args.runs:
        labels = [str(path) for path in args.runs]
        runs = [analyze_path(path, args.input_format) for path in args.runs]
    else:
        saved = load_runs(_history_file(args), args.last)
        labels = [f"{run.timestamp} {run.source}" for run in saved]
        runs = [run.result for run in saved]
    if len(runs) < 2:
        raise ValueError("Need at least two runs to look for flaky tests (pass runs or save more history)")
    for run in runs:
        _warn(run)
    flaky = find_flaky(runs)
    if args.format == "json":
        print(json.dumps({"runs": labels, "flaky": flaky}, indent=2))
    elif not flaky:
        print(f"No flaky tests across {len(runs)} runs.")
    else:
        print(f"Flaky tests across {len(runs)} runs ({len(flaky)}):")
        for name, history in flaky.items():
            print(f"  {name}: {' '.join(history)}")
    return EXIT_OK


def _history(args: argparse.Namespace) -> int:
    runs = load_runs(_history_file(args), args.last)
    slowest = slowest_on_average(runs, args.slowest) if args.slowest > 0 else []
    if args.format == "json":
        payload = {
            "runs": [
                {"timestamp": run.timestamp, "source": run.source, "exit_code": run.exit_code}
                | dict(summary_of(run.result))
                for run in runs
            ],
            "slowest": [vars(timing) for timing in slowest],
        }
        print(json.dumps(payload, indent=2))
        return EXIT_OK

    print(f"Last {len(runs)} runs:")
    print(f"  {'when (UTC)':<25} {'tests':>5} {'passed':>6} {'failed':>6} {'rate':>7}  source")
    for run in runs:
        r = run.result
        rate = f"{r.success_rate}%"
        print(f"  {run.timestamp:<25} {r.total_tests:>5} {r.passed:>6} {r.failed:>6} {rate:>7}  {run.source}")
    if slowest:
        print(f"\nSlowest tests on average (top {len(slowest)}):")
        for timing in slowest:
            print(f"  {timing.average:>8.3f}s avg  {timing.maximum:>8.3f}s max  {timing.runs:>3} runs  {timing.name}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"analyze": _analyze, "run": _run, "compare": _compare, "flaky": _flaky, "history": _history}
    try:
        return handlers[args.command](args)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
