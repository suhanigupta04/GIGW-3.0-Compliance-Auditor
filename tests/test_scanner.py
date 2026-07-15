from types import SimpleNamespace

from app.core.scoring import score_findings
from app.knowledge.clauses_loader import get_clause_catalog
from app.pipeline.audit_validation import validate_audit_result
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
        "skip_navigation_target_valid": True,
        "all_links": [],
        "email_count": 1,
        "phone_number_count": 1,
        "social_link_count": 1,
        "hindi_content_present": True,
        "url_policy": {"domain_status": "manual", "hostname": "example.com"},
        "site_crawl": {
            "pages": [
                {
                    "final_url": "https://example.com",
                    "status": "completed",
                    "source": "seed",
                    "signals": {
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
                        "skip_navigation_target_valid": True,
                        "email_count": 1,
                        "phone_number_count": 1,
                        "social_link_count": 1,
                        "hindi_content_present": True,
                    },
                    "headers": {},
                }
            ]
        },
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
    assert q21["confidence"] == 0.94
    assert q21["audit_mode"] == "readiness"
    assert q21["evidence_locations"]
    assert q21["evidence_locations"][-1]["evidence_type"] == "url_policy"


def test_official_mode_marks_non_government_domain_as_failure() -> None:
    result = run_full_audit(
        _page(audit_mode="official_pre_audit", domain_policy_status="fail")
    )
    q21 = next(finding for finding in result["findings"] if finding["clause_id"] == "Q21")

    assert q21["status"] == "fail"
    assert "not eligible" in q21["evidence"]


def test_findings_include_page_level_evidence_locations() -> None:
    findings = run_full_audit(_page())["findings"]
    q05 = next(finding for finding in findings if finding["clause_id"] == "Q05")
    s01 = next(finding for finding in findings if finding["clause_id"] == "S01")

    assert q05["evidence_locations"][0]["page_url"] == "https://example.com"
    assert q05["evidence_locations"][0]["signal"] == "has_last_updated"
    assert s01["evidence_locations"][0]["evidence_type"] == "backend_evidence_required"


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


def test_link_only_quality_signals_are_partial_not_full_passes() -> None:
    findings = run_full_audit(_page())["findings"]

    for clause_id in ("Q09", "Q10", "Q11", "Q12", "Q14"):
        finding = next(finding for finding in findings if finding["clause_id"] == clause_id)
        assert finding["status"] == "partial"
        assert finding["manual_review_reason"]
        assert finding["metadata"]["current_evidence_depth"]


def test_ai_targeted_manual_findings_remain_automatable() -> None:
    findings = run_full_audit(_page())["findings"]

    for clause_id in ("Q01", "Q02", "Q25", "S01", "S03"):
        finding = next(finding for finding in findings if finding["clause_id"] == clause_id)
        assert finding["status"] == "manual"
        assert finding["automatable"] is True
        assert finding["manual_review_reason"]


def test_q24_social_links_are_partial_not_manual_when_detected() -> None:
    q24 = next(
        finding
        for finding in run_full_audit(_page())["findings"]
        if finding["clause_id"] == "Q24"
    )

    assert q24["status"] == "partial"
    assert q24["manual_review_reason"]
    assert q24["metadata"]["social_link_count"] == 1


def test_q24_absence_in_bounded_evidence_does_not_become_failure() -> None:
    q24 = next(
        finding
        for finding in run_full_audit(_page(social_link_count=0))["findings"]
        if finding["clause_id"] == "Q24"
    )

    assert q24["status"] == "partial"
    assert q24["manual_review_reason"]


def test_bounded_absence_does_not_create_quality_or_language_failures() -> None:
    findings = run_full_audit(
        _page(
            has_about_link=False,
            has_contact_link=False,
            has_feedback_link=False,
            has_india_gov_reference=False,
            has_help_link=False,
            email_count=0,
            phone_number_count=0,
            social_link_count=0,
            hindi_content_present=False,
        )
    )["findings"]
    by_clause = {finding["clause_id"]: finding for finding in findings}

    for clause_id in ("Q09", "Q10", "Q11", "Q12", "Q14", "Q24", "L10"):
        assert by_clause[clause_id]["status"] == "partial"
        assert by_clause[clause_id]["manual_review_reason"]


def test_metadata_presence_and_minimum_content_signals_do_not_overclaim_passes() -> None:
    findings = run_full_audit(_page())["findings"]
    q17 = next(finding for finding in findings if finding["clause_id"] == "Q17")
    q18 = [finding for finding in findings if finding["clause_id"] == "Q18"]

    assert q17["status"] == "partial"
    assert q17["manual_review_reason"]
    assert all(finding["status"] == "partial" for finding in q18)
    assert all(finding["manual_review_reason"] for finding in q18)


def test_https_without_hsts_is_partial() -> None:
    s02 = next(
        finding
        for finding in run_full_audit(_page(headers={}))["findings"]
        if finding["clause_id"] == "S02"
    )

    assert s02["status"] == "partial"
    assert "Strict-Transport-Security" in s02["evidence"]


def test_alt_attribute_presence_without_quality_review_is_partial() -> None:
    a01 = next(
        finding
        for finding in run_full_audit(_page())["findings"]
        if finding["clause_id"] == "A01"
    )

    assert a01["status"] == "partial"
    assert a01["manual_review_reason"]


def test_no_observed_img_elements_does_not_claim_a01_pass() -> None:
    a01 = next(
        finding
        for finding in run_full_audit(
            _page(image_count=0, images_missing_alt=0, images_empty_alt=0)
        )["findings"]
        if finding["clause_id"] == "A01"
    )

    assert a01["status"] == "partial"
    assert a01["manual_review_reason"]


def test_skip_navigation_requires_a_real_destination_target() -> None:
    a27 = next(
        finding
        for finding in run_full_audit(
            _page(has_skip_navigation=True, skip_navigation_target_valid=False)
        )["findings"]
        if finding["clause_id"] == "A27"
    )

    assert a27["status"] == "partial"
    assert "does not point to a valid" in a27["evidence"]
    assert a27["manual_review_reason"]
    assert {location["signal"] for location in a27["evidence_locations"]} == {
        "has_skip_navigation",
        "skip_navigation_target_valid",
    }


def test_title_presence_does_not_claim_descriptive_title_compliance() -> None:
    a28 = next(
        finding
        for finding in run_full_audit(_page(title="Example Department Portal"))["findings"]
        if finding["clause_id"] == "A28"
    )

    assert a28["status"] == "partial"
    assert a28["manual_review_reason"]
    assert a28["metadata"]["current_evidence_depth"] == "single_page_title_presence"


def test_known_placeholder_title_is_a_failure() -> None:
    a28 = next(
        finding
        for finding in run_full_audit(_page(title="Untitled"))["findings"]
        if finding["clause_id"] == "A28"
    )

    assert a28["status"] == "fail"
    assert a28["manual_review_reason"] is None


def test_multiple_ways_check_does_not_require_search_and_sitemap_specifically() -> None:
    a31 = next(
        finding
        for finding in run_full_audit(
            _page(has_nav=True, has_search=True, has_sitemap_link=False)
        )["findings"]
        if finding["clause_id"] == "A31"
    )

    assert a31["status"] == "partial"
    assert a31["metadata"]["observed_methods"] == ["site navigation", "search"]
    assert "Both required" not in a31["evidence"]
    assert a31["manual_review_reason"]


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

    assert score["total_checks"] == 25
    assert score["manual_review_required"] > 0
    assert score["scored_checks"] == score["passed"] + score["failed"]
    assert score["evidence_limited_checks"] == (
        score["partial"]
        + score["manual_review_required"]
        + score["not_checked"]
        + score["errors"]
    )
    assert score["evidence_coverage_percent"] < 60
    assert score["rating"] == "No Scored Checks"
    assert score["compliance_score"] is None
    assert score["tested_compliance_score"] is None
    assert score["final_gigw_score"] is None
    assert score["compliance_score_publishable"] is False
    assert score["observed_scored_checks_score"] is None
    assert score["critical_importance_pending_review"] > 0
    assert "not a full GIGW compliance determination" in score["rating_note"]


def test_scoring_never_publishes_compliance_without_official_clause_ids() -> None:
    findings = [
        SimpleNamespace(status="pass", severity="major", automatable=True)
        for _ in range(8)
    ] + [
        SimpleNamespace(status="fail", severity="critical", automatable=True),
        SimpleNamespace(status="partial", severity="major", automatable=True),
    ]

    score = score_findings(findings)

    assert score["evidence_coverage_percent"] == 90
    assert score["critical_failures"] == 1
    assert score["rating"] == "Critical Issues Observed"
    assert score["tested_compliance_score"] == 89
    assert score["compliance_score"] == 89
    assert score["final_gigw_score"] is None
    assert score["compliance_score_publishable"] is False


def test_scoring_can_publish_only_after_all_official_clauses_are_judged() -> None:
    clause_ids = [clause.clause_id for clause in get_clause_catalog().all()]
    findings = [
        SimpleNamespace(
            clause_id=clause_id,
            status="fail" if index == 0 else "pass",
            severity="critical" if index == 0 else "major",
            automatable=True,
        )
        for index, clause_id in enumerate(clause_ids)
    ]

    score = score_findings(findings)

    assert score["catalog_judged_clause_count"] == 88
    assert score["catalog_judgement_coverage_percent"] == 100
    assert score["compliance_score_publishable"] is True
    assert score["final_gigw_score"] == score["tested_compliance_score"]
    assert score["rating"] == "Critical Issues Observed"


def test_active_scanner_output_passes_audit_validation_without_warnings() -> None:
    validation = validate_audit_result(run_full_audit(_page()))

    assert validation.valid is True
    assert validation.errors == []
    assert validation.warnings == []
