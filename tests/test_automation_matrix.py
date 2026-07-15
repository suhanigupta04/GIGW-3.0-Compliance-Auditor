from app.knowledge.automation_matrix import (
    load_automation_matrix,
    validate_automation_matrix_file,
    validate_automation_matrix_payload,
)
from app.knowledge.clauses_loader import get_clause_catalog


def test_automation_matrix_covers_every_catalog_clause() -> None:
    catalog = get_clause_catalog()
    matrix = load_automation_matrix()
    entries = matrix["entries"]

    assert len(entries) == len(catalog.all()) == 88
    assert {entry["clause_id"] for entry in entries} == {
        clause.clause_id for clause in catalog.all()
    }


def test_automation_matrix_is_structurally_valid() -> None:
    result = validate_automation_matrix_file()

    assert result.valid is True
    assert result.entry_count == 88
    assert result.errors == []
    assert result.implementation_counts["implemented"] > 0
    assert result.implementation_counts.get("planned", 0) == 0
    assert result.implementation_counts["backend_required"] > 0
    assert result.implementation_counts["partially_implemented"] > 0
    assert result.implementation_counts["implemented"] >= 44


def test_automation_matrix_has_no_primary_manual_method() -> None:
    matrix = load_automation_matrix()
    manual_entries = [
        entry["clause_id"]
        for entry in matrix["entries"]
        if entry["primary_method"] == "manual"
        or entry["best_possible_automation"] == "manual"
    ]

    assert manual_entries == []
    assert matrix["metadata"]["matrix_status"] == "target_max_automation_review_v2"
    assert "Manual review is retained only as confidence/authenticity gate" in (
        matrix["metadata"]["basis"][-1]
    )


def test_automation_matrix_requires_ai_strategy_fields() -> None:
    matrix = load_automation_matrix()
    entry = matrix["entries"][0]

    assert entry["automation_strategy"]
    assert entry["evidence_channels"]
    assert entry["human_review_policy"]
    assert entry["page_level_mapping"]


def test_automation_matrix_rejects_missing_clause_entry() -> None:
    matrix = load_automation_matrix()
    payload = {
        "metadata": matrix["metadata"],
        "entries": matrix["entries"][:-1],
    }

    result = validate_automation_matrix_payload(payload)

    assert result.valid is False
    assert any("missing automation matrix entry" in error for error in result.errors)


def test_automation_matrix_rejects_catalog_metadata_drift() -> None:
    matrix = load_automation_matrix()
    payload = {
        "metadata": matrix["metadata"],
        "entries": [dict(entry) for entry in matrix["entries"]],
    }
    payload["entries"][0]["catalog_check_method"] = "manual"

    result = validate_automation_matrix_payload(payload)

    assert result.valid is False
    assert any("catalog_check_method does not match catalog" in error for error in result.errors)
