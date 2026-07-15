from app.knowledge.gap_analysis import build_guideline_gap_analysis


def test_guideline_gap_analysis_maps_all_catalog_clauses() -> None:
    analysis = build_guideline_gap_analysis()

    assert analysis["schema_version"] == "1.0"
    assert analysis["clause_count"] == 88
    assert len(analysis["clauses"]) == 88
    assert analysis["summary"]["backend_optional_clause_count"] >= 1
    assert "browser_automation" in analysis["summary"]["method_counts"]


def test_guideline_gap_analysis_marks_backend_as_optional_not_blocking() -> None:
    analysis = build_guideline_gap_analysis()
    by_clause = {clause["clause_id"]: clause for clause in analysis["clauses"]}

    assert by_clause["S01"]["backend_optional"] is True
    assert "Optional backend/evaluator evidence workflow" in by_clause["S01"]["next_engineering_layers"]
    assert by_clause["Q06"]["backend_optional"] is False
