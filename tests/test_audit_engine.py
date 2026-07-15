from app.engine.audit_engine import build_engine_assessment
from app.engine.executor import run_current_clause_executors
from app.engine.planner import build_audit_execution_plan
from app.core.scoring import score_finding_records
from app.evidence.graph import build_evidence_graph
from app.knowledge.clauses_loader import get_clause_catalog


def _plan() -> dict:
    graph = build_evidence_graph(
        {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "discovered_url_count": 1,
            "frontier_url_count": 0,
            "limits_reached": [],
            "page_status_counts": {"completed": 1},
            "robots": {"status": "loaded"},
            "sitemap_urls": [],
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {"title": "Example"},
                }
            ],
        },
        [],
        audit_url="https://example.gov.in/",
    )
    return build_audit_execution_plan(
        {"crawl": {"pages": [{"status": "completed"}]}},
        graph,
    ).to_dict()


def test_audit_engine_rejects_final_decision_not_authorized_by_plan() -> None:
    plan = _plan()
    limited = next(
        record
        for record in plan["clauses"]
        if record["execution_allowed"] and not record["final_judgement_allowed"]
    )
    clause = get_clause_catalog().require(limited["clause_id"])

    assessment = build_engine_assessment(
        [
            {
                "clause_id": clause.clause_id,
                "status": "pass",
                "reference": clause.gigw_reference,
                "confidence": 0.5,
                "evidence_locations": [{"page_url": "https://example.gov.in/"}],
            }
        ],
        plan,
    )

    assert assessment["valid"] is False
    assert assessment["accepted_findings"] == []
    assert assessment["rejected_findings"][0]["reasons"] == [
        "final_judgement_not_allowed_by_plan",
        "final_status_not_allowed",
    ]
    assert assessment["summary"]["rejection_reason_counts"] == {
        "final_judgement_not_allowed_by_plan": 1,
        "final_status_not_allowed": 1,
    }
    assert assessment["summary"]["final_judgement_clause_count"] == 0


def test_audit_engine_accepts_bounded_observation_from_partial_checker() -> None:
    plan = _plan()
    limited = next(
        record
        for record in plan["clauses"]
        if record["execution_allowed"] and not record["final_judgement_allowed"]
    )
    clause = get_clause_catalog().require(limited["clause_id"])

    assessment = build_engine_assessment(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": min(float(limited["confidence_ceiling"]), 0.5),
                "evidence_locations": [{"page_url": "https://example.gov.in/"}],
            }
        ],
        plan,
    )

    assert assessment["valid"] is True
    assert len(assessment["accepted_findings"]) == 1
    assert assessment["summary"]["bounded_observation_clause_count"] == 1
    assert assessment["decision_summary"]["bounded_observation_clause_count"] == 1
    assert assessment["decision_summary"]["scored_pass_fail_clause_count"] == 0
    assert limited["clause_id"] in assessment["decision_summary"]["bounded_observation_clause_ids"]


def test_audit_engine_rejects_bounded_observation_without_page_evidence() -> None:
    plan = _plan()
    limited = next(
        record
        for record in plan["clauses"]
        if record["execution_allowed"] and not record["final_judgement_allowed"]
    )
    clause = get_clause_catalog().require(limited["clause_id"])

    assessment = build_engine_assessment(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": min(float(limited["confidence_ceiling"]), 0.5),
                "evidence_locations": [],
            }
        ],
        plan,
    )

    assert assessment["valid"] is False
    assert assessment["accepted_findings"] == []
    assert assessment["rejected_findings"][0]["reasons"] == [
        "bounded_observation_missing_page_evidence"
    ]


def test_audit_engine_rejects_judgement_without_numeric_confidence() -> None:
    plan = _plan()
    limited = next(
        record
        for record in plan["clauses"]
        if record["execution_allowed"] and not record["final_judgement_allowed"]
    )
    clause = get_clause_catalog().require(limited["clause_id"])

    assessment = build_engine_assessment(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": None,
                "evidence_locations": [{"page_url": "https://example.gov.in/"}],
            }
        ],
        plan,
    )

    assert assessment["valid"] is False
    assert assessment["rejected_findings"][0]["reasons"] == [
        "judgement_confidence_missing_or_invalid"
    ]


def test_audit_engine_rejects_finding_that_cites_unplanned_evidence_id() -> None:
    plan = _plan()
    limited = next(
        record
        for record in plan["clauses"]
        if record["execution_allowed"] and not record["final_judgement_allowed"]
    )
    limited["evidence_ids"] = ["ev_allowed"]
    clause = get_clause_catalog().require(limited["clause_id"])

    assessment = build_engine_assessment(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": min(float(limited["confidence_ceiling"]), 0.5),
                "evidence_locations": [
                    {
                        "page_url": "https://example.gov.in/",
                        "evidence_id": "ev_not_in_plan",
                    }
                ],
            }
        ],
        plan,
    )

    assert assessment["valid"] is False
    assert assessment["rejected_findings"][0]["reasons"] == [
        "finding_cites_evidence_ids_outside_execution_plan"
    ]


def test_audit_engine_accepts_finding_that_cites_planned_evidence_id() -> None:
    plan = _plan()
    limited = next(
        record
        for record in plan["clauses"]
        if record["execution_allowed"] and not record["final_judgement_allowed"]
    )
    limited["evidence_ids"] = ["ev_allowed"]
    clause = get_clause_catalog().require(limited["clause_id"])

    assessment = build_engine_assessment(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": min(float(limited["confidence_ceiling"]), 0.5),
                "evidence_locations": [
                    {
                        "page_url": "https://example.gov.in/",
                        "evidence_id": "ev_allowed",
                    }
                ],
            }
        ],
        plan,
    )

    assert assessment["valid"] is True
    assert len(assessment["accepted_findings"]) == 1


def test_audit_engine_scores_static_rule_findings_without_rendered_evidence() -> None:
    page = {
        "requested_url": "https://example.gov.in/",
        "final_url": "https://example.gov.in/",
        "status": "completed",
        "source": "seed",
        "signals": {
            "title": "Example Government Portal",
            "language": "en",
            "has_last_updated": True,
            "last_updated_dates": [
                {"raw_date": "22 June 2026", "normalized_date": "2026-06-22"}
            ],
            "has_skip_navigation": True,
            "skip_navigation_target_valid": True,
            "has_search": True,
            "has_sitemap_link": True,
            "has_nav": True,
            "form_count": 1,
            "form_control_count": 2,
            "form_controls_missing_labels": 0,
            "forms": [{"input_count": 2, "controls_missing_labels": 0}],
            "under_construction_indicators": [],
            "links": [{"href": "/", "text": "Home"}],
        },
    }
    crawl = {
        "requested_url": "https://example.gov.in/",
        "status": "completed",
        "stop_reason": "queue_exhausted",
        "frontier_url_count": 0,
        "discovered_url_count": 1,
        "limits_reached": [],
        "page_status_counts": {"completed": 1},
        "robots": {"status": "loaded"},
        "sitemap_urls": [],
        "pages": [page],
    }
    audit_result = {"url": "https://example.gov.in/", "crawl": crawl}

    findings, _trace = run_current_clause_executors(audit_result, seed_findings=[])
    graph = build_evidence_graph(crawl, findings, audit_url=audit_result["url"])
    plan = build_audit_execution_plan({"crawl": crawl}, graph).to_dict()
    assessment = build_engine_assessment(findings, plan)
    score = score_finding_records(assessment["accepted_findings"])

    scored_clause_ids = {
        finding["clause_id"]
        for finding in assessment["accepted_findings"]
        if finding["status"] in {"pass", "fail"}
    }
    assert {"Q05", "A27", "A28", "A38", "A45"}.issubset(scored_clause_ids)
    assert score["scored_checks"] >= 5
    assert score["tested_compliance_score"] is not None
    assert assessment["decision_summary"]["scored_pass_fail_clause_count"] >= 5
    assert assessment["decision_summary"]["accepted_final_judgement_clause_count"] >= 5
    assert assessment["decision_summary"]["official_clause_count"] == 88
    assert assessment["decision_summary"]["checker_not_implemented_clause_count"] == 0
    assert assessment["decision_summary"]["backend_evidence_required_clause_count"] >= 1
    assert assessment["decision_summary"]["limited_checker_coverage_clause_count"] >= 1
    assert "Bounded observations" in assessment["decision_summary"]["decision_note"]
    assert "confidence_exceeds_clause_ceiling" not in assessment["summary"][
        "rejection_reason_counts"
    ]
    assert "final_status_not_allowed" not in assessment["summary"][
        "rejection_reason_counts"
    ]
