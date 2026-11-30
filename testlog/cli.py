"""Command-line interface: testlog analyze | compare | run | flaky."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .compare import compare_results, compare_tests, find_flaky
from .loader import INPUT_FORMATS, analyze_path
from .models import AnalysisResult
from .reports import REPORT_FORMATS, render, render_comparison, render_markdown, write_github_summary, write_reports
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
    run.add_argument("command_line", nargs=argparse.REMAINDER, help="Command to execute after --.")

    flaky = commands.add_parser("flaky", help="Find tests that pass in some runs and fail in others.")
    flaky.add_argument("runs", type=Path, nargs="+", help="Two or more runs (files or directories), oldest first.")
    _add_input_option(flaky)
    flaky.add_argument("--format", choices=("text", "json"), default="text")
    return parser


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
    if len(args.runs) < 2:
        raise ValueError("Give at least two runs to look for flaky tests")
    runs = [analyze_path(path, args.input_format) for path in args.runs]
    for run in runs:
        _warn(run)
    flaky = find_flaky(runs)
    if args.format == "json":
        print(json.dumps({"runs": [str(path) for path in args.runs], "flaky": flaky}, indent=2))
    elif not flaky:
        print(f"No flaky tests across {len(runs)} runs.")
    else:
        print(f"Flaky tests across {len(runs)} runs ({len(flaky)}):")
        for name, history in flaky.items():
            print(f"  {name}: {' '.join(history)}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"analyze": _analyze, "run": _run, "compare": _compare, "flaky": _flaky}
    try:
        return handlers[args.command](args)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    raise SystemExit(main())
