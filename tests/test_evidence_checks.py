from app.scanners.evidence_checks import (
    merge_acquired_evidence_findings,
    run_acquired_evidence_checks,
    validate_evidence_check_registry,
)


def _audit_result(link_summary: dict, *, crawl_status: str = "completed", stop_reason: str = "queue_exhausted") -> dict:
    return {
        "audit_mode": "readiness",
        "crawl": {
            "status": crawl_status,
            "stop_reason": stop_reason,
            "frontier_url_count": 0,
        },
        "link_check": {
            "status": "completed",
            "summary": link_summary,
            "links": [],
        },
    }


def test_l07_pass_requires_exhaustive_untruncated_verified_scope() -> None:
    findings = run_acquired_evidence_checks(
        _audit_result(
            {
                "checked_count": 5,
                "broken_count": 0,
                "unverified_count": 0,
                "remaining_count": 0,
                "truncated_count": 0,
                "limit_reached": False,
            }
        )
    )
    finding = next(item for item in findings if item.clause_id == "L07")

    assert finding.clause_id == "L07"
    assert finding.status == "pass"
    assert finding.metadata["crawl_exhausted"] is True


def test_l07_remains_partial_when_link_scope_was_truncated() -> None:
    findings = run_acquired_evidence_checks(
        _audit_result(
            {
                "checked_count": 5,
                "broken_count": 0,
                "unverified_count": 0,
                "remaining_count": 0,
                "truncated_count": 3,
                "limit_reached": True,
            }
        )
    )
    finding = next(item for item in findings if item.clause_id == "L07")

    assert finding.status == "partial"
    assert finding.metadata["scope_truncated"] is True


def test_l07_fails_only_on_confirmed_broken_link_evidence() -> None:
    result = _audit_result(
        {
            "checked_count": 1,
            "broken_count": 1,
            "unverified_count": 0,
            "remaining_count": 0,
            "truncated_count": 0,
            "limit_reached": False,
        }
    )
    result["link_check"]["links"] = [
        {
            "url": "https://example.gov.in/missing",
            "source_pages": ["https://example.gov.in/"],
            "status": "broken",
            "http_status_code": 404,
        }
    ]

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "L07")

    assert finding.status == "fail"
    assert finding.confidence == 0.94
    assert finding.evidence_locations[0]["metadata"]["target_url"] == "https://example.gov.in/missing"


def test_l07_does_not_pass_when_rendered_route_second_pass_is_incomplete() -> None:
    result = _audit_result(
        {
            "checked_count": 5,
            "broken_count": 0,
            "unverified_count": 0,
            "remaining_count": 0,
            "truncated_count": 0,
            "limit_reached": False,
        }
    )
    result["rendered_link_discovery"] = {
        "second_pass": {
            "status": "partial",
            "remaining_target_count": 2,
        }
    }

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "L07")

    assert finding.status == "partial"
    assert finding.metadata["supplemental_scope_exhausted"] is False


def test_acquired_evidence_check_registry_is_valid() -> None:
    validation = validate_evidence_check_registry()

    assert validation["valid"] is True
    assert validation["registered_clause_ids"] == [
        "Q01",
        "Q02",
        "Q03",
        "Q05",
        "Q06",
        "Q07",
        "Q08",
        "Q09",
        "Q10",
        "Q11",
        "Q12",
        "Q14",
        "Q17",
        "Q18",
        "Q19",
        "Q21",
        "Q23",
        "Q24",
        "Q25",
        "A01",
        "A09",
        "A12",
        "A13",
        "A16",
        "A27",
        "A28",
        "A30",
        "A31",
        "A32",
        "A38",
        "A42",
        "A43",
        "A44",
        "A45",
        "A46",
        "A48",
        "A49",
        "S02",
        "L07",
        "L01",
        "L04",
        "L06",
        "L08",
        "L09",
        "L10",
    ]


def test_q21_acquired_evidence_uses_url_policy_result() -> None:
    result = _audit_result({})
    result["url"] = "https://example.gov.in/"
    result["url_policy"] = {
        "url": "https://example.gov.in/",
        "domain_status": "pass",
        "hostname": "example.gov.in",
        "fetch_allowed": True,
        "is_https": True,
        "is_official_government_domain": True,
        "is_eligible_institution_domain": False,
        "reason": "Domain is eligible under the GIGW domain policy.",
    }

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "Q21")

    assert finding.status == "pass"
    assert finding.confidence == 0.94
    assert finding.evidence_locations[0]["evidence_type"] == "url_policy"
    assert finding.metadata["current_evidence_depth"] == "url_policy_domain_eligibility"


def test_a01_acquired_evidence_fails_on_missing_img_alt_attributes() -> None:
    result = _audit_result({})
    result["crawl"]["pages"] = [
        {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "signals": {
                "image_count": 3,
                "images_missing_alt": 1,
                "images_empty_alt": 1,
                "all_images": [{"src": "/logo.png", "alt": None}],
            },
        }
    ]

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "A01")

    assert finding.status == "fail"
    assert finding.confidence == 0.8
    assert finding.evidence_locations[0]["evidence_type"] == "html_image_inventory"
    assert finding.metadata["alt_meaningfulness_verified"] is False


def test_q18_acquired_finding_replaces_both_legacy_sub_check_findings() -> None:
    result = _audit_result({})
    result["crawl"]["pages"] = [
        {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "signals": {
                "title": "Department Portal",
                "has_contact_link": True,
                "page_classification": {"page_types": ["homepage"]},
                "links": [],
            },
        }
    ]
    q18 = next(finding for finding in run_acquired_evidence_checks(result) if finding.clause_id == "Q18")

    merged = merge_acquired_evidence_findings(
        [
            {"clause_id": "Q18", "sub_check_id": "Q18.search", "status": "partial"},
            {"clause_id": "Q18", "sub_check_id": "Q18.sitemap", "status": "partial"},
            {"clause_id": "Q21", "status": "pass"},
        ],
        [q18],
    )

    assert len([finding for finding in merged if finding["clause_id"] == "Q18"]) == 1
    assert next(finding for finding in merged if finding["clause_id"] == "Q18")["sub_check_id"] is None
    assert any(finding["clause_id"] == "Q21" for finding in merged)


def test_s02_fails_on_confirmed_http_transport() -> None:
    result = _audit_result({})
    result["url"] = "http://example.gov.in/"
    result["security_evidence"] = {"headers": {"pages": [], "summary": {}}}

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "S02")

    assert finding.status == "fail"
    assert finding.confidence == 0.99


def test_s02_does_not_fail_when_final_url_is_unavailable() -> None:
    result = _audit_result({})
    result["security_evidence"] = {}

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "S02")

    assert finding.status == "manual"
    assert finding.confidence == 0.2


def test_s02_remains_partial_even_with_strong_public_passive_evidence() -> None:
    result = _audit_result({})
    result["url"] = "https://example.gov.in/"
    result["security_evidence"] = {
        "tls": {
            "status": "completed",
            "tls_version": "TLSv1.3",
            "certificate": {"sha256": "abc"},
        },
        "headers": {
            "checked_page_count": 2,
            "summary": {"all_pages_hsts": True, "all_pages_csp": True},
            "pages": [
                {
                    "page_url": "https://example.gov.in/",
                    "present": {"strict-transport-security": "max-age=31536000"},
                    "missing": [],
                }
            ],
        },
    }

    finding = next(item for item in run_acquired_evidence_checks(result) if item.clause_id == "S02")

    assert finding.status == "partial"
    assert finding.confidence == 0.86
    assert finding.metadata["backend_hosting_controls_verified"] is False
