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
        "evidence_locations": [
            {
                "page_url": "https://example.com",
                "evidence_type": "url_policy",
            }
        ],
    }
    return {
        "schema_version": "1.0",
        "generated_at": "2026-06-02T00:00:00+00:00",
        "audit": {
            "status": "completed",
            "url": "https://example.com",
            "audit_mode": "official_pre_audit",
            "audit_profile": {
                "profile_id": "complete",
                "label": "Complete GIGW audit",
            },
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
        "summary": {
            "coverage": {
                "catalog_clause_count": 88,
                "current_finding_count": 25,
                "active_catalog_clause_count": 18,
                "implementation_counts": {"backend_required": 9},
                "coverage_note": "Coverage note for testing.",
            },
            "confidence": {
                "cumulative_confidence_score": 83.5,
            },
            "crawl": {
                "status": "partial",
                "stop_reason": "max_pages_reached",
                "completed_pages": 3,
                "frontier_url_count": 2,
                "completeness_note": "Crawl note for testing.",
            },
            "rendered_evidence": {
                "status": "completed",
                "focusable_count": 2,
                "page_error_count": 0,
                "render_note": "Render note for testing.",
            },
            "accessibility_analysis": {
                "check_count": 8,
                "fail_count": 1,
                "analysis_note": "Accessibility note for testing.",
            },
            "security": {
                "tls_status": "completed",
                "tls_version": "TLSv1.3",
                "security_note": "Security note for testing.",
            },
            "evidence_readiness": {
                "complete_count": 12,
                "partial_count": 60,
                "missing_count": 16,
            },
            "execution_plan": {
                "execution_allowed_count": 31,
                "final_judgement_allowed_count": 5,
            },
            "engine_decision_validation": {
                "valid": False,
                "errors": ["Unsupported final judgement."],
            },
            "engine_assessment": {
                "accepted_finding_count": 12,
                "rejected_finding_count": 1,
            },
            "ai_task_plan": {
                "task_count": 42,
            },
            "ai_execution": {
                "rejected_output_count": 2,
            },
            "ai_layer_readiness": {
                "scoring_ready_layer_count": 1,
            },
            "ai_scoring_gate": {
                "scoring_accepted_ai_finding_count": 3,
                "blocked_ai_finding_count": 4,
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
    assert "Complete GIGW audit" in html
    assert "Q21" in html
    assert "GIGW public pre-audit score" in html
    assert "Clauses accounted" in html
    assert "Passed clauses" in html
    assert "Failed clauses" in html
    assert "Manual evidence required" in html
    assert "Not scored" in html
    assert "Pages crawled" in html
    assert "Crawl status" in html
    assert "Rendered target pages" in html
    assert "Accessibility pages tested" in html
    assert "Accessibility violations" in html
    assert "Documents inspected" in html
    assert "Links checked" in html
    assert "Broken links" in html
    assert "Crawl status" in html
    assert "Pages crawled" in html
    assert "Rendered target pages" in html
    assert "Crawl note for testing." in html
    assert "Location" in html
    assert "Observed risk" in html
    assert "Observed critical failure" in html
    assert "Official 88-Clause Results" not in html


def test_html_report_escapes_finding_content() -> None:
    report = _json_report()
    report["findings_by_domain"]["quality"][0]["evidence"] = "<script>alert('x')</script>"

    html = build_html_report(report)

    assert "<script>" not in html
    assert "&lt;script&gt;" in html
