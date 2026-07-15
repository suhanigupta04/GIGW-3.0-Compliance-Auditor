from __future__ import annotations

from app.ai.benchmark_coverage import (
    BenchmarkCoverageConfig,
    analyze_benchmark_coverage,
    evaluate_benchmark_coverage,
)


def _case(
    case_id: str,
    clause_id: str,
    *,
    domain: str = "quality",
    method: str = "nlp",
    roles: list[str] | None = None,
    expected_status: str = "partial",
    review_status: str = "reviewed",
) -> dict:
    return {
        "case_id": case_id,
        "review_status": review_status,
        "task": {
            "clause_id": clause_id,
            "domain": domain,
            "primary_method": method,
            "ai_roles": roles or ["nlp"],
        },
        "expectation": {"expected_status": expected_status},
    }


def test_analyze_benchmark_coverage_counts_dimensions() -> None:
    coverage = analyze_benchmark_coverage(
        [
            _case("case-q09-pass", "Q09", expected_status="partial"),
            _case(
                "case-a01-fail",
                "A01",
                domain="accessibility",
                method="vlm",
                roles=["vlm", "nlp"],
                expected_status="fail",
            ),
        ]
    )

    assert coverage["total_cases"] == 2
    assert coverage["clause_counts"] == {"A01": 1, "Q09": 1}
    assert coverage["domain_counts"] == {"accessibility": 1, "quality": 1}
    assert coverage["method_counts"] == {"nlp": 1, "vlm": 1}
    assert coverage["ai_role_counts"] == {"nlp": 2, "vlm": 1}
    assert coverage["expected_status_counts"] == {"fail": 1, "partial": 1}
    assert coverage["cases_by_clause"]["Q09"] == ["case-q09-pass"]


def test_evaluate_benchmark_coverage_passes_required_dimensions() -> None:
    result = evaluate_benchmark_coverage(
        [
            _case("case-q09-a", "Q09"),
            _case("case-q09-b", "Q09", expected_status="abstain"),
            _case(
                "case-a01",
                "A01",
                domain="accessibility",
                method="vlm",
                roles=["vlm"],
                expected_status="fail",
            ),
        ],
        BenchmarkCoverageConfig(
            min_total_cases=3,
            required_clause_ids={"Q09", "A01"},
            required_domains={"quality", "accessibility"},
            required_methods={"nlp", "vlm"},
            required_ai_roles={"nlp", "vlm"},
            required_expected_statuses={"partial", "abstain", "fail"},
            min_cases_per_clause=1,
        ),
    )

    assert result["passed"] is True
    assert result["violations"] == []


def test_evaluate_benchmark_coverage_reports_missing_requirements() -> None:
    result = evaluate_benchmark_coverage(
        [_case("case-q09", "Q09", review_status="needs_review")],
        BenchmarkCoverageConfig(
            min_total_cases=2,
            required_clause_ids={"Q09", "A01"},
            required_domains={"accessibility"},
            required_methods={"vlm"},
            required_ai_roles={"vlm"},
            required_expected_statuses={"fail"},
            min_cases_per_clause=2,
            require_all_reviewed=True,
        ),
    )

    assert result["passed"] is False
    assert "total_cases 1 below required 2" in result["violations"]
    assert "missing required clause coverage: A01" in result["violations"]
    assert "Q09 case count 1 below required 2" in result["violations"]
    assert "missing required domain coverage: accessibility" in result["violations"]
    assert "missing required method coverage: vlm" in result["violations"]
    assert "missing required AI role coverage: vlm" in result["violations"]
    assert "missing required expected-status coverage: fail" in result["violations"]
    assert "unreviewed case count 1 exceeds allowed 0" in result["violations"]
