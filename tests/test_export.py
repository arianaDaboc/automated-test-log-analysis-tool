import csv
import json

from analyzer import analyze_log, write_reports


def test_writes_json_summary_and_csv_results(tmp_path):
    log = tmp_path / "run.log"
    log.write_text("[2026-10-08 12:00:00] INFO A PASSED\n", encoding="utf-8")
    output_dir = tmp_path / "reports"

    json_path, csv_path = write_reports(analyze_log(log), output_dir)

    summary = json.loads(json_path.read_text(encoding="utf-8"))
    with csv_path.open(encoding="utf-8", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))
    assert summary["total_tests"] == 1
    assert summary["tests"][0]["name"] == "A"
    assert rows == [{"name": "A", "status": "PASSED", "duration": "", "error": ""}]
