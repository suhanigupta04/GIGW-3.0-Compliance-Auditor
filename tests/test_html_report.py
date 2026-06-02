from app.reports.html_report import build_html_report


def _json_report() -> dict:
    finding = {
        "clause_id": "Q21",
        "domain": "quality",
        "status": "fail",
        "severity": "critical",
        "title": "Website uses an eligible government domain",
        "evidence": "Domain is not eligible: https://example.com",
        "fix": "Use gov.in or nic.in.",
    }
    return {
        "schema_version": "1.0",
        "generated_at": "2026-06-02T00:00:00+00:00",
        "audit": {
            "status": "completed",
            "url": "https://example.com",
            "audit_mode": "official_pre_audit",
            "score": {
                "compliance_score": 72,
                "rating": "Partially Compliant",
                "passed": 12,
                "critical_failures": 1,
            },
            "clause_catalog": {
                "guideline_version": "GIGW 3.0",
                "catalog_status": "seed_current_automated_checks",
            },
        },
        "findings_by_domain": {"quality": [finding]},
        "findings": [finding],
    }


def test_html_report_renders_audit_summary_and_findings() -> None:
    html = build_html_report(_json_report())

    assert "<!doctype html>" in html
    assert "GIGW 3.0 Pre-Audit Report" in html
    assert "https://example.com" in html
    assert "Q21" in html
    assert "Partially Compliant" in html


def test_html_report_escapes_finding_content() -> None:
    report = _json_report()
    report["findings_by_domain"]["quality"][0]["evidence"] = "<script>alert('x')</script>"

    html = build_html_report(report)

    assert "<script>" not in html
    assert "&lt;script&gt;" in html

