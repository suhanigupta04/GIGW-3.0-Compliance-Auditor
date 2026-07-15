from app.scanners.accessibility_engine_checks import (
    merge_accessibility_engine_findings,
    run_accessibility_engine_checks,
)


def _analysis(status: str, clause_ids: list[str], *, page_url: str = "https://example.gov.in/") -> dict:
    return {
        "status": "fail" if status == "violation" else "partial",
        "engine": "axe-core",
        "rules": [
            {
                "rule_id": "image-alt",
                "engine": "axe-core",
                "status": status,
                "impact": "critical",
                "page_url": page_url,
                "wcag_success_criteria": ["1.1.1"],
                "related_gigw_clauses": clause_ids,
                "help_url": "https://dequeuniversity.com/rules/axe/image-alt",
                "nodes": [
                    {
                        "target": ["img.logo"],
                        "failure_summary": "Element does not have an alt attribute.",
                    }
                ],
            }
        ],
    }


def test_axe_violation_becomes_traceable_gigw_failure() -> None:
    findings = run_accessibility_engine_checks([_analysis("violation", ["A01"])])

    assert len(findings) == 1
    finding = findings[0]
    assert finding.clause_id == "A01"
    assert finding.status == "fail"
    assert finding.method == "accessibility_engine"
    assert finding.automation_level == "external_tool"
    assert finding.evidence_locations[0]["selector"] == "img.logo"
    assert finding.manual_review_reason is None
    assert finding.confidence <= 0.95


def test_axe_violation_confidence_respects_clause_matrix_ceiling() -> None:
    finding = run_accessibility_engine_checks([_analysis("violation", ["A14"])])[0]

    assert finding.status == "fail"
    assert finding.confidence == 0.9


def test_axe_incomplete_becomes_partial_not_failure() -> None:
    finding = run_accessibility_engine_checks([_analysis("incomplete", ["A01"])])[0]

    assert finding.status == "partial"
    assert finding.manual_review_reason
    assert finding.confidence == 0.65


def test_axe_passes_create_scoped_passes_for_directly_testable_clauses() -> None:
    analysis = _analysis("violation", ["A14"])
    analysis["rules"][0]["status"] = "pass"

    findings = run_accessibility_engine_checks([analysis])

    assert len(findings) == 1
    assert findings[0].clause_id == "A14"
    assert findings[0].status == "pass"
    assert findings[0].confidence == 0.78
    assert findings[0].metadata["pass_rule_count"] == 1


def test_axe_passes_do_not_create_whole_clause_passes_for_unsupported_clauses() -> None:
    analysis = _analysis("violation", ["A01"])
    analysis["rules"][0]["status"] = "pass"

    assert run_accessibility_engine_checks([analysis]) == []


def test_engine_failure_replaces_weaker_existing_result() -> None:
    engine_finding = run_accessibility_engine_checks([_analysis("violation", ["A01"])])[0]
    merged = merge_accessibility_engine_findings(
        [{"clause_id": "A01", "status": "manual"}, {"clause_id": "Q05", "status": "pass"}],
        [engine_finding],
        audit_mode="readiness",
    )

    assert next(item for item in merged if item["clause_id"] == "A01")["status"] == "fail"
    assert any(item["clause_id"] == "Q05" for item in merged)


def test_engine_incomplete_does_not_replace_existing_failure() -> None:
    engine_finding = run_accessibility_engine_checks([_analysis("incomplete", ["A01"])])[0]
    existing = {"clause_id": "A01", "status": "fail", "evidence": "Existing conclusive failure."}

    assert merge_accessibility_engine_findings([existing], [engine_finding])[0] is existing
