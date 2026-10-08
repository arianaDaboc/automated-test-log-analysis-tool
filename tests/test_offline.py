"""Smoke tests using only the Python standard library."""

import tempfile
import unittest
from pathlib import Path

from analyzer import analyze_log, compare_results


class AnalyzerSmokeTests(unittest.TestCase):
    def test_sample_counts_and_failure_details(self):
        project_root = Path(__file__).resolve().parents[1]
        result = analyze_log(project_root / "sample.log")
        self.assertEqual((result.total_tests, result.passed, result.failed), (2, 1, 1))
        self.assertEqual((result.errors, result.warnings, result.success_rate), (1, 1, 50.0))
        self.assertEqual(result.tests[1].error, "Connection timeout")
        self.assertEqual(result.tests[1].duration, 1.0)

    def test_compare_reports_after_minus_before(self):
        with tempfile.TemporaryDirectory() as folder:
            before_log = Path(folder) / "before.log"
            after_log = Path(folder) / "after.log"
            before_log.write_text("[2026-10-08 12:00:00] INFO A FAILED\n", encoding="utf-8")
            after_log.write_text("[2026-10-08 12:00:00] INFO A PASSED\n", encoding="utf-8")
            changes = compare_results(analyze_log(before_log), analyze_log(after_log))
            self.assertEqual(changes["passed"], 1)
            self.assertEqual(changes["failed"], -1)
            self.assertEqual(changes["success_rate"], 100.0)


if __name__ == "__main__":
    unittest.main()
