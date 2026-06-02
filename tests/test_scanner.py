from types import SimpleNamespace

from app.core.scoring import score_findings
from app.scanners.gigw_scanner import run_full_audit


def _page(**overrides: object) -> dict:
    page = {
        "status": "completed",
        "final_url": "https://example.com",
        "audit_mode": "readiness",
        "domain_policy_status": "manual",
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
    page.update(overrides)
    return page


def test_scanner_returns_production_metadata_for_findings() -> None:
    result = run_full_audit(_page())
    q21 = next(finding for finding in result["findings"] if finding["clause_id"] == "Q21")

    assert result["status"] == "completed"
    assert q21["status"] == "manual"
    assert q21["method"] == "rule"
    assert q21["automation_level"] == "automated"
    assert q21["confidence"] == 0.95
    assert q21["audit_mode"] == "readiness"


def test_official_mode_marks_non_government_domain_as_failure() -> None:
    result = run_full_audit(
        _page(audit_mode="official_pre_audit", domain_policy_status="fail")
    )
    q21 = next(finding for finding in result["findings"] if finding["clause_id"] == "Q21")

    assert q21["status"] == "fail"
    assert "not eligible" in q21["evidence"]


def test_q18_sub_checks_map_to_official_clause_id() -> None:
    findings = run_full_audit(_page())["findings"]
    q18_findings = [finding for finding in findings if finding["clause_id"] == "Q18"]

    assert {finding["sub_check_id"] for finding in q18_findings} == {
        "Q18.search",
        "Q18.sitemap",
    }
    assert {finding["check_key"] for finding in q18_findings} == {
        "search_present",
        "sitemap_present",
    }
    assert "Q18a" not in {finding["clause_id"] for finding in findings}
    assert "Q18b" not in {finding["clause_id"] for finding in findings}


def test_scoring_excludes_manual_checks_from_compliance_denominator() -> None:
    findings = run_full_audit(_page())["findings"]
    score = score_findings(
        SimpleNamespace(
            status=finding["status"],
            severity=finding["severity"],
            automatable=finding["automatable"],
        )
        for finding in findings
    )

    assert score["total_checks"] == 23
    assert score["manual_review_required"] > 0
    assert score["scored_checks"] == score["total_checks"] - score["manual_review_required"]
