from app.engine.official_summary import build_official_88_clause_audit_summary


def test_official_summary_always_builds_complete_public_preaudit_score() -> None:
    ledger = {
        "rows": [
            {
                "clause_id": "Q05",
                "domain": "quality",
                "title": "Last updated",
                "primary_method": "rule",
                "accepted_statuses": ["pass"],
                "accepted_finding_count": 1,
                "evidence_id_count": 2,
                "disposition": "ready_for_current_checker",
            },
            {
                "clause_id": "Q10",
                "domain": "quality",
                "title": "Contact information",
                "primary_method": "rule",
                "accepted_statuses": ["fail"],
                "accepted_finding_count": 1,
                "evidence_id_count": 2,
                "disposition": "ready_for_current_checker",
            },
            {
                "clause_id": "S02",
                "domain": "cybersecurity",
                "title": "Backend security controls",
                "primary_method": "backend_audit",
                "accepted_statuses": [],
                "accepted_finding_count": 0,
                "evidence_id_count": 0,
                "disposition": "backend_evidence_required",
            },
            {
                "clause_id": "Q01",
                "domain": "quality",
                "title": "Visual identity",
                "primary_method": "vlm",
                "accepted_statuses": ["partial"],
                "accepted_finding_count": 1,
                "evidence_id_count": 2,
                "execution_allowed": True,
                "disposition": "limited_checker_coverage",
            },
        ]
    }

    summary = build_official_88_clause_audit_summary(ledger)
    rows = {row["clause_id"]: row for row in summary["clause_rows"]}

    assert summary["official_clause_count"] == 4
    assert summary["full_score_available"] is True
    assert summary["complete_public_score"] == 50
    assert summary["assessment_coverage_percent"] == 100.0
    assert summary["assessment_pass_count"] == 1
    assert summary["assessment_fail_count"] == 1
    assert summary["assessment_not_applicable_count"] == 0
    assert summary["assessment_manual_required_count"] == 1
    assert summary["assessment_not_tested_count"] == 1
    assert rows["Q01"]["assessment_result"] == "not_tested"
    assert rows["Q01"]["assessment_basis"] == "Collected evidence did not support a final pass/fail judgement"
    assert rows["S02"]["assessment_result"] == "manual_required"
    assert rows["S02"]["assessment_basis"] == "Requires backend or owner-provided evidence"
