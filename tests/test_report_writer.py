import json

from app.reports.writer import safe_report_stem, write_reports


def test_safe_report_stem_uses_hostname() -> None:
    assert safe_report_stem("https://www.india.gov.in/path?q=1") == "www-india-gov-in"


def test_safe_report_stem_sanitizes_unusual_values() -> None:
    assert safe_report_stem("https://Example.COM:443/a b") == "example-com"
    assert safe_report_stem(None) == "gigw-audit-report"


def test_write_reports_writes_json_and_html(tmp_path) -> None:
    reports = {
        "json": {"schema_version": "1.0", "audit": {"url": "https://example.com"}},
        "html": "<!doctype html><html><body>Report</body></html>",
    }

    written = write_reports(reports, tmp_path, report_stem="example-com")

    assert written.json_path.exists()
    assert written.html_path.exists()
    assert json.loads(written.json_path.read_text(encoding="utf-8"))["schema_version"] == "1.0"
    assert "Report" in written.html_path.read_text(encoding="utf-8")

