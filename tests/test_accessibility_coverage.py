from app.accessibility.coverage import build_accessibility_clause_coverage
from app.accessibility.external_engine import normalize_axe_results
from app.reports.json_report import build_json_report


def _axe_analysis() -> dict:
    return normalize_axe_results(
        {
            "url": "https://example.gov.in/",
            "violations": [
                {
                    "id": "image-alt",
                    "impact": "critical",
                    "help": "Images must have alternate text",
                    "tags": ["wcag111"],
                    "nodes": [{"target": ["img.logo"]}],
                }
            ],
            "passes": [
                {
                    "id": "html-has-lang",
                    "help": "The html element must have a lang attribute",
                    "tags": ["wcag311"],
                    "nodes": [{"target": ["html"]}],
                }
            ],
            "incomplete": [],
            "inapplicable": [],
        },
        "https://example.gov.in/",
    )


def test_accessibility_clause_coverage_maps_all_official_accessibility_clauses() -> None:
    coverage = build_accessibility_clause_coverage([_axe_analysis()])
    clauses_by_id = {record["clause_id"]: record for record in coverage["clauses"]}

    assert coverage["accessibility_clause_count"] == 50
    assert coverage["full_accessibility_claim"] is False
    assert coverage["axe_related_clause_count"] >= 2
    assert clauses_by_id["A01"]["axe_status"] == "violation_evidence"
    assert clauses_by_id["A38"]["axe_status"] == "pass_supporting_evidence"
    assert clauses_by_id["A01"]["coverage_status"] in {
        "axe_evidence_only",
        "axe_and_engine_executor",
    }
    assert coverage["not_currently_executed_clause_count"] > 0
    assert "full accessibility compliance certificate" in coverage["coverage_note"]


def test_json_report_includes_accessibility_clause_coverage_summary() -> None:
    report = build_json_report(
        {
            "url": "https://example.gov.in/",
            "status": "completed",
            "findings": [],
            "external_accessibility_analyses": [_axe_analysis()],
        }
    )

    coverage = report["accessibility_clause_coverage"]
    summary = report["summary"]["accessibility_clause_coverage"]

    assert coverage["accessibility_clause_count"] == 50
    assert summary["accessibility_clause_count"] == 50
    assert summary["full_accessibility_claim"] is False
    assert summary["axe_related_clause_count"] == coverage["axe_related_clause_count"]
