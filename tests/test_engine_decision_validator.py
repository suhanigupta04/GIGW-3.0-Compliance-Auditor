from copy import deepcopy

from app.engine.decision_validator import validate_findings_against_execution_plan
from app.engine.planner import build_audit_execution_plan
from app.evidence.graph import build_evidence_graph
from app.knowledge.clauses_loader import get_clause_catalog


def _graph() -> dict:
    return build_evidence_graph(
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


def _plan() -> dict:
    graph = _graph()
    return build_audit_execution_plan(
        {"crawl": {"pages": [{"status": "completed"}]}},
        graph,
    ).to_dict()


def test_decision_validator_accepts_non_judgement_for_blocked_clause() -> None:
    plan = _plan()
    blocked = next(
        clause for clause in plan["clauses"] if not clause["execution_allowed"]
    )
    clause = get_clause_catalog().require(blocked["clause_id"])

    result = validate_findings_against_execution_plan(
        [
            {
                "clause_id": clause.clause_id,
                "status": "not_checked",
                "reference": clause.gigw_reference,
                "confidence": 0.0,
                "evidence_locations": [],
            }
        ],
        plan,
    )

    assert result.valid is True


def test_decision_validator_rejects_final_judgement_from_limited_checker() -> None:
    plan = _plan()
    limited = next(
        clause
        for clause in plan["clauses"]
        if clause["execution_allowed"] and not clause["final_judgement_allowed"]
    )
    clause = get_clause_catalog().require(limited["clause_id"])

    result = validate_findings_against_execution_plan(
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

    assert result.valid is False
    assert any("does not permit that final status" in error for error in result.errors)


def test_decision_validator_rejects_confidence_above_clause_ceiling() -> None:
    plan = _plan()
    executable = next(clause for clause in plan["clauses"] if clause["execution_allowed"])
    clause = get_clause_catalog().require(executable["clause_id"])
    bounded = {
        "clause_id": clause.clause_id,
        "status": "partial",
        "reference": clause.gigw_reference,
        "confidence": executable["confidence_ceiling"],
        "evidence_locations": [{"page_url": "https://example.gov.in/"}],
    }
    too_confident = deepcopy(bounded)
    too_confident["confidence"] = executable["confidence_ceiling"] + 0.01

    result = validate_findings_against_execution_plan([too_confident], plan)

    assert result.valid is False
    assert any("exceeds the clause ceiling" in error for error in result.errors)


def test_decision_validator_rejects_bounded_judgement_without_page_evidence() -> None:
    plan = _plan()
    executable = next(clause for clause in plan["clauses"] if clause["execution_allowed"])
    clause = get_clause_catalog().require(executable["clause_id"])

    result = validate_findings_against_execution_plan(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": executable["confidence_ceiling"],
                "evidence_locations": [],
            }
        ],
        plan,
    )

    assert result.valid is False
    assert any("bounded judgement has no page-level evidence_locations" in error for error in result.errors)


def test_decision_validator_rejects_judgement_without_numeric_confidence() -> None:
    plan = _plan()
    executable = next(clause for clause in plan["clauses"] if clause["execution_allowed"])
    clause = get_clause_catalog().require(executable["clause_id"])

    result = validate_findings_against_execution_plan(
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

    assert result.valid is False
    assert any("judgement confidence must be numeric" in error for error in result.errors)


def test_decision_validator_rejects_finding_that_cites_unplanned_evidence_id() -> None:
    plan = _plan()
    executable = next(clause for clause in plan["clauses"] if clause["execution_allowed"])
    executable["evidence_ids"] = ["ev_allowed"]
    clause = get_clause_catalog().require(executable["clause_id"])

    result = validate_findings_against_execution_plan(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": executable["confidence_ceiling"],
                "evidence_locations": [
                    {
                        "page_url": "https://example.gov.in/",
                        "evidence_id": "ev_missing",
                    }
                ],
            }
        ],
        plan,
    )

    assert result.valid is False
    assert any("outside the execution plan: ev_missing" in error for error in result.errors)


def test_decision_validator_accepts_finding_that_cites_planned_evidence_id() -> None:
    plan = _plan()
    executable = next(clause for clause in plan["clauses"] if clause["execution_allowed"])
    executable["evidence_ids"] = ["ev_allowed"]
    clause = get_clause_catalog().require(executable["clause_id"])

    result = validate_findings_against_execution_plan(
        [
            {
                "clause_id": clause.clause_id,
                "status": "partial",
                "reference": clause.gigw_reference,
                "confidence": executable["confidence_ceiling"],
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

    assert result.valid is True
