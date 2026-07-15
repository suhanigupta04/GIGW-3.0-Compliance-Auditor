from app.pipeline.audit_validation import validate_audit_findings, validate_audit_result


def _valid_finding() -> dict:
    return {
        "clause_id": "Q05",
        "domain": "quality",
        "title": "Last updated information available",
        "status": "pass",
        "severity": "major",
        "evidence": "Last updated date found.",
        "fix": "Keep last updated date visible.",
        "automation_level": "automated",
        "method": "rule",
        "confidence": 0.9,
        "reference": "GIGW 3.0 Quality Guideline 5",
        "evidence_locations": [
            {
                "page_url": "https://example.gov.in/",
                "signal": "has_last_updated",
            }
        ],
    }


def test_validate_audit_findings_accepts_valid_catalog_mapped_finding() -> None:
    result = validate_audit_findings([_valid_finding()])

    assert result.valid is True
    assert result.errors == []
    assert result.finding_count == 1


def test_validate_audit_findings_rejects_unknown_clause() -> None:
    finding = _valid_finding()
    finding["clause_id"] = "BAD99"

    result = validate_audit_findings([finding])

    assert result.valid is False
    assert any("unknown clause_id" in error for error in result.errors)


def test_validate_audit_findings_rejects_catalog_domain_mismatch() -> None:
    finding = _valid_finding()
    finding["domain"] = "accessibility"

    result = validate_audit_findings([finding])

    assert result.valid is False
    assert any("does not match catalog domain" in error for error in result.errors)


def test_validate_audit_findings_rejects_bad_confidence_and_status() -> None:
    finding = _valid_finding()
    finding["status"] = "maybe"
    finding["confidence"] = 1.25

    result = validate_audit_findings([finding])

    assert result.valid is False
    assert any("invalid status" in error for error in result.errors)
    assert any("confidence must be between 0 and 1" in error for error in result.errors)


def test_validate_audit_result_requires_dictionary() -> None:
    result = validate_audit_result(None)

    assert result.valid is False
    assert "audit_result must be a dictionary." in result.errors


def test_validation_rejects_duplicate_clause_findings_without_named_subchecks() -> None:
    first = _valid_finding()
    second = {**_valid_finding(), "status": "fail", "evidence": "Conflicting evidence."}

    result = validate_audit_findings([first, second])

    assert result.valid is False
    assert any("without distinct named sub-checks" in error for error in result.errors)


def test_validation_allows_distinct_named_subchecks_for_one_clause() -> None:
    first = {**_valid_finding(), "sub_check_id": "Q05.first"}
    second = {
        **_valid_finding(),
        "sub_check_id": "Q05.second",
        "status": "partial",
        "evidence": "Second evidence channel remains incomplete.",
    }

    result = validate_audit_findings([first, second])

    assert result.valid is True
