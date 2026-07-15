from copy import deepcopy

from app.engine.planner import build_audit_execution_plan
from app.engine.validator import validate_execution_plan
from app.evidence.graph import build_evidence_graph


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


def test_execution_plan_validator_accepts_planner_output() -> None:
    graph = _graph()
    plan = build_audit_execution_plan({"crawl": {"pages": [{"status": "completed"}]}}, graph)

    result = validate_execution_plan(plan.to_dict(), graph)

    assert result.valid is True
    assert result.errors == []
    assert result.clause_count == 88


def test_execution_plan_validator_rejects_changed_official_statement() -> None:
    graph = _graph()
    plan = build_audit_execution_plan({"crawl": {"pages": [{"status": "completed"}]}}, graph).to_dict()
    broken = deepcopy(plan)
    broken["clauses"][0]["official_statement"] = "Invented wording"

    result = validate_execution_plan(broken, graph)

    assert result.valid is False
    assert any("official_statement does not match catalog" in error for error in result.errors)


def test_execution_plan_validator_rejects_unbounded_final_judgement_from_partial_checker() -> None:
    graph = _graph()
    plan = build_audit_execution_plan(
        {
            "crawl": {"pages": [{"status": "completed"}]},
            "rendered_pages": [{"status": "completed", "text_sample": "Example"}],
        },
        graph,
    ).to_dict()
    partial = next(
        clause
        for clause in plan["clauses"]
        if clause["implementation_status"] == "partially_implemented"
    )
    partial["final_judgement_allowed"] = True

    result = validate_execution_plan(plan, graph)

    assert result.valid is False
    assert any("requires at least one allowed final status" in error for error in result.errors)
