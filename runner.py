"""Run a command, preserve its output, and analyze pytest-style results."""

from __future__ import annotations

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from analyzer import AnalysisResult, analyze_log, write_reports

PYTEST_ITEM = re.compile(r"^\s*(?P<nodeid>\S+::\S+)\s+(?P<status>PASSED|FAILED|SKIPPED)(?:\s+\[[^\]]+\])?\s*$")
PYTEST_FAILURE = re.compile(r"^\s*FAILED\s+(?P<nodeid>\S+?)(?:\s+-\s+(?P<reason>.*))?\s*$")


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _safe_name(name: str) -> str:
    return re.sub(r"\s+", "_", name)


def run_command(command: list[str], output_dir: Path) -> tuple[AnalysisResult, int, float, Path]:
    """Execute a command and create a normalized, analyzable log.

    For ``pytest -v``, each displayed test case becomes a result. Other
    commands are represented by one command-level pass/fail result.
    """
    if not command:
        raise ValueError("Provide a command after --, for example: python -m pytest -v")

    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = _timestamp()
    start_clock = time.perf_counter()
    completed = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    elapsed = round(time.perf_counter() - start_clock, 3)
    finished_at = _timestamp()
    raw_output = completed.stdout or ""

    output_path = output_dir / "command_output.txt"
    output_path.write_text(raw_output, encoding="utf-8")

    failures: dict[str, str] = {}
    for line in raw_output.splitlines():
        failure = PYTEST_FAILURE.match(line)
        if failure:
            failures[failure.group("nodeid")] = failure.group("reason") or "Test failed; see command_output.txt"

    items: list[tuple[str, str]] = []
    for line in raw_output.splitlines():
        item = PYTEST_ITEM.match(line)
        if item:
            items.append((item.group("nodeid"), item.group("status")))

    log_lines: list[str] = []
    if items:
        for nodeid, status in items:
            if status == "SKIPPED":
                log_lines.append(f"[{finished_at}] WARNING {nodeid} SKIPPED")
                continue
            name = _safe_name(nodeid)
            log_lines.append(f"[{started_at}] INFO {name} {status}")
            if status == "FAILED":
                reason = failures.get(nodeid, "Test failed; see command_output.txt")
                log_lines.append(f"[{finished_at}] ERROR {reason}")

    if not items or (completed.returncode != 0 and not any(status == "FAILED" for _, status in items)):
        status = "PASSED" if completed.returncode == 0 else "FAILED"
        log_lines.append(f"[{started_at}] INFO TestCommand started")
        log_lines.append(f"[{finished_at}] INFO TestCommand {status}")
        if completed.returncode != 0:
            last_line = next((line.strip() for line in reversed(raw_output.splitlines()) if line.strip()), "")
            reason = last_line or f"Command exited with code {completed.returncode}"
            log_lines.append(f"[{finished_at}] ERROR {reason}")

    log_path = output_dir / "test_run.log"
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    result = analyze_log(log_path)
    write_reports(result, output_dir)

    metadata_path = output_dir / "run.json"
    metadata_path.write_text(
        json.dumps(
            {
                "command": command,
                "exit_code": completed.returncode,
                "duration_seconds": elapsed,
                "log_file": log_path.name,
                "raw_output_file": output_path.name,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return result, completed.returncode, elapsed, log_path
