from app.core.enums import AutomationLevel, Domain
from app.knowledge.catalog_validator import validate_catalog_file, validate_catalog_payload
from app.knowledge.catalog_provenance import compute_catalog_record_hash
from app.knowledge.clauses_loader import get_clause_catalog


def test_seed_catalog_loads_current_checks() -> None:
    catalog = get_clause_catalog()

    assert len(catalog.all()) == 88
    assert catalog.metadata["guideline_version"] == "GIGW 3.0"
    assert catalog.metadata["catalog_status"] == "official_full"
    assert catalog.metadata["provenance_required"] is True
    assert catalog.metadata["expected_total_clauses"] == 88
    assert len(catalog.by_domain(Domain.QUALITY)) == 25
    assert len(catalog.by_domain(Domain.ACCESSIBILITY)) == 50
    assert len(catalog.by_domain(Domain.CYBERSECURITY)) == 3
    assert len(catalog.by_domain(Domain.LIFECYCLE)) == 10


def test_q21_is_mode_sensitive_domain_clause() -> None:
    q21 = get_clause_catalog().require("Q21")

    assert q21.domain == Domain.QUALITY
    assert q21.automation_level == AutomationLevel.AUTOMATED
    assert "audit-mode-sensitive" in q21.tags


def test_catalog_uses_target_automation_not_manual_default() -> None:
    catalog = get_clause_catalog()
    manual_clauses = [
        clause.clause_id
        for clause in catalog.all()
        if clause.automation_level == AutomationLevel.MANUAL
    ]

    assert manual_clauses == []
    assert catalog.metadata["automation_metadata_policy"].startswith(
        "automation_level and check_method describe target maximum defensible automation"
    )


def test_catalog_is_structurally_valid_and_complete() -> None:
    result = validate_catalog_file()

    assert result.valid is True
    assert result.clause_count == 88
    assert result.expected_total_clauses == 88
    assert result.warnings == []
    assert not any("domain 'quality'" in warning for warning in result.warnings)
    assert not any("domain 'accessibility'" in warning for warning in result.warnings)
    assert not any("domain 'cybersecurity'" in warning for warning in result.warnings)


def test_complete_catalog_status_enforces_expected_counts() -> None:
    catalog = get_clause_catalog()
    payload = {
        "metadata": {
            **catalog.metadata,
            "catalog_status": "complete",
            "expected_total_clauses": 88,
        },
        "clauses": [clause.to_dict() for clause in catalog.all()[:-1]],
    }

    result = validate_catalog_payload(payload)

    assert result.valid is False
    assert any("expected 88" in error for error in result.errors)


def test_provenance_required_enforces_source_line_fields() -> None:
    catalog = get_clause_catalog()
    clauses = [clause.to_dict() for clause in catalog.all()]
    clauses[0].pop("source_line_start")
    payload = {
        "metadata": {
            **catalog.metadata,
            "provenance_required": True,
        },
        "clauses": clauses,
    }

    result = validate_catalog_payload(payload)

    assert result.valid is False
    assert any("missing provenance fields" in error for error in result.errors)


def test_catalog_record_hashes_cover_every_clause_and_validate() -> None:
    catalog = get_clause_catalog()

    assert all(
        clause.catalog_record_hash == compute_catalog_record_hash(clause.to_dict())
        for clause in catalog.all()
    )


def test_catalog_validator_rejects_transcription_changed_without_hash_update() -> None:
    catalog = get_clause_catalog()
    clauses = [clause.to_dict() for clause in catalog.all()]
    clauses[0]["statement"] += " altered"
    payload = {"metadata": catalog.metadata, "clauses": clauses}

    result = validate_catalog_payload(payload)

    assert result.valid is False
    assert any("catalog_record_hash does not match" in error for error in result.errors)
