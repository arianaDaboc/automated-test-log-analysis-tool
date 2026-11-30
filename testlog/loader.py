"""Pick the right parser for a file, and combine whole directories of results."""

from __future__ import annotations

import json
from pathlib import Path

from .junit_parser import parse_junit_xml
from .log_parser import parse_log_text
from .models import AnalysisResult
from .pytest_parser import looks_like_pytest, parse_pytest_text

INPUT_FORMATS = ("auto", "log", "pytest", "junit")
DIRECTORY_PATTERNS = ("*.log", "*.xml", "*.txt")
RUN_METADATA = "run.json"


def detect_format(path: Path, text: str) -> str:
    if path.suffix.lower() == ".xml" or text.lstrip().startswith("<"):
        return "junit"
    log = parse_log_text(text)
    if log.tests:
        return "log"
    if looks_like_pytest(text):
        return "pytest"
    return "log"


def analyze_file(path: Path, input_format: str = "auto") -> AnalysisResult:
    if input_format not in INPUT_FORMATS:
        raise ValueError(f"Unknown input format: {input_format}")
    text = path.read_text(encoding="utf-8", errors="replace")
    fmt = detect_format(path, text) if input_format == "auto" else input_format
    source = str(path)
    if fmt == "junit":
        return parse_junit_xml(text, source)
    if fmt == "pytest":
        return parse_pytest_text(text, source)
    return parse_log_text(text, source)


def _run_source(run_dir: Path) -> Path | None:
    """A folder written by `testlog run` names the one file to re-analyse."""
    try:
        metadata = json.loads((run_dir / RUN_METADATA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    name = metadata.get("source_file") or metadata.get("log_file")
    return run_dir / name if isinstance(name, str) else None


def collect_files(directory: Path) -> list[Path]:
    """List result files in a directory tree.

    Inside a `testlog run` folder only its source file is used, so the same
    tests are not counted from the log, the XML and the raw output at once.
    In other folders, .log and .xml files are read (.txt only if it is pytest output).
    """
    files: set[Path] = set()
    run_dirs = {meta.parent for meta in directory.rglob(RUN_METADATA)}
    for run_dir in run_dirs:
        source = _run_source(run_dir)
        if source and source.is_file():
            files.add(source)

    for pattern in DIRECTORY_PATTERNS:
        for path in directory.rglob(pattern):
            if not path.is_file() or any(parent in run_dirs for parent in path.parents):
                continue
            if path.suffix.lower() == ".txt" and not looks_like_pytest(
                path.read_text(encoding="utf-8", errors="replace")
            ):
                continue
            files.add(path)
    return sorted(files)


def analyze_path(path: Path, input_format: str = "auto") -> AnalysisResult:
    """Analyze one file or combine every result file in a directory."""
    if path.is_file():
        return analyze_file(path, input_format)
    if not path.is_dir():
        raise FileNotFoundError(f"No such file or directory: {path}")
    files = collect_files(path)
    if not files:
        raise ValueError(f"No .log, .xml or pytest .txt files found in {path}")
    results: list[AnalysisResult] = []
    for file in files:
        try:
            results.append(analyze_file(file, input_format))
        except ValueError as error:
            results.append(AnalysisResult(tests=[], errors=0, warnings=0, notes=[str(error)]))
    return AnalysisResult.merge(results)
