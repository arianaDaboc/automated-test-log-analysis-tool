"""testlog: run test suites, parse their logs and turn them into readable reports."""

from .compare import compare_results, compare_tests, find_flaky
from .loader import analyze_file, analyze_path
from .log_parser import analyze_log, parse_log_text
from .models import AnalysisResult, TestResult
from .reports import print_summary, summary_dict, write_reports
from .runner import run_command

__version__ = "0.2.0"

__all__ = [
    "AnalysisResult",
    "TestResult",
    "analyze_file",
    "analyze_log",
    "analyze_path",
    "compare_results",
    "compare_tests",
    "find_flaky",
    "parse_log_text",
    "print_summary",
    "run_command",
    "summary_dict",
    "write_reports",
]
