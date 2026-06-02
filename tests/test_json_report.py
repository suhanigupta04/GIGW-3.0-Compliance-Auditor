from app.reports.json_report import build_json_report
from app.scanners.gigw_scanner import run_full_audit


def _audit_result() -> dict:
    page = {
        "status": "completed",
        "final_url": "https://example.com",
        "audit_mode": "official_pre_audit",
        "domain_policy_status": "fail",
        "is_https": True,
        "is_gov_in_domain": False,
        "has_last_updated": True,
        "has_about_link": True,
        "has_contact_link": True,
        "has_feedback_link": True,
        "has_india_gov_reference": True,
        "has_help_link": True,
        "title": "Sample Department Portal",
        "language": "en",
        "meta_description": "Sample government portal.",
        "meta_keywords": "sample, government",
        "has_search": True,
        "has_sitemap_link": True,
        "image_count": 1,
        "images_missing_alt": 0,
        "images_empty_alt": 0,
        "has_skip_navigation": True,
        "all_links": [],
        "hindi_content_present": True,
    }
    result = run_full_audit(page)
    result["audit_mode"] = "official_pre_audit"
    result["clause_catalog"] = {
        "guideline_version": "GIGW 3.0",
        "schema_version": "1.0",
    }
    return result


def test_json_report_contains_audit_metadata_and_summary() -> None:
    report = build_json_report(_audit_result())

    assert report["schema_version"] == "1.0"
    assert report["audit"]["audit_mode"] == "official_pre_audit"
    assert report["audit"]["clause_catalog"]["guideline_version"] == "GIGW 3.0"
    assert report["summary"]["total_findings"] == 23
    assert report["summary"]["by_domain"]["quality"] > 0


def test_json_report_exposes_manual_and_critical_findings() -> None:
    report = build_json_report(_audit_result())

    manual_ids = {finding["clause_id"] for finding in report["summary"]["manual_review_required"]}
    critical_ids = {finding["clause_id"] for finding in report["summary"]["critical_failures"]}

    assert "Q01" in manual_ids
    assert "Q21" in critical_ids
    assert "quality" in report["findings_by_domain"]

