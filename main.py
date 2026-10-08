"""Command-line interface for the automated test log analyzer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from analyzer import analyze_path, compare_results, print_summary, summary_dict, write_reports
from runner import run_command


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze automated test logs.")
    commands = parser.add_subparsers(dest="command", required=True)

    analyze = commands.add_parser("analyze", help="Analyze one log file or a directory of logs.")
    analyze.add_argument("path", type=Path)
    analyze.add_argument("--output", type=Path, default=Path("reports"), help="Report output directory.")

    compare = commands.add_parser("compare", help="Compare two directories of log files.")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)

    run = commands.add_parser("run", help="Run a command, save its log, and analyze the result.")
    run.add_argument("--output", type=Path, default=Path("runs/latest"), help="Run output directory.")
    run.add_argument("command_line", nargs=argparse.REMAINDER, help="Command to execute after --.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "analyze":
            result = analyze_path(args.path)
            print_summary(result)
            json_path, csv_path = write_reports(result, args.output)
            print(f"\nReports written: {json_path}, {csv_path}")
            return 0

        if args.command == "run":
            command = args.command_line
            if command and command[0] == "--":
                command = command[1:]
            result, exit_code, elapsed, log_path = run_command(command, args.output)
            print_summary(result)
            print(f"\nRun duration: {elapsed:.3f}s")
            print(f"Execution log: {log_path}")
            print(f"Reports: {args.output / 'summary.json'}, {args.output / 'results.csv'}")
            return exit_code

        before = analyze_path(args.before)
        after = analyze_path(args.after)
        print("Metric changes (after - before):")
        for metric, change in compare_results(before, after).items():
            print(f"{metric}: {change:+}")
        return 0
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
