from app.engine.plan_finalization import finalize_findings_from_execution_plan


def test_plan_finalization_replaces_partial_with_plan_approved_final_judgement() -> None:
    findings = [
        {
            "clause_id": "A38",
            "status": "partial",
            "reference": "GIGW 3.0 Accessibility Guideline 38",
            "confidence": 0.7,
            "evidence_locations": [{"page_url": "https://example.gov.in/"}],
        }
    ]
    execution_plan = {
        "clauses": [
            {
                "clause_id": "A38",
                "primary_method": "rule",
                "implementation_status": "implemented",
                "final_judgement_allowed": True,
                "allowed_final_statuses": ["pass"],
                "evidence_ids": ["ev_language"],
                "collected_evidence_channels": ["public_crawl"],
                "confidence_ceiling": 0.9,
            }
        ]
    }

    finalized, summary = finalize_findings_from_execution_plan(findings, execution_plan)

    assert summary["generated_final_finding_count"] == 1
    assert len(finalized) == 1
    assert finalized[0]["clause_id"] == "A38"
    assert finalized[0]["status"] == "pass"
    assert finalized[0]["evidence_locations"][0]["evidence_id"] == "ev_language"


def test_plan_finalization_does_not_invent_judgement_without_plan_evidence() -> None:
    findings = [
        {
            "clause_id": "A38",
            "status": "partial",
            "reference": "GIGW 3.0 Accessibility Guideline 38",
            "confidence": 0.7,
            "evidence_locations": [{"page_url": "https://example.gov.in/"}],
        }
    ]
    execution_plan = {
        "clauses": [
            {
                "clause_id": "A38",
                "final_judgement_allowed": True,
                "allowed_final_statuses": ["pass"],
                "evidence_ids": [],
                "confidence_ceiling": 0.9,
            }
        ]
    }

    finalized, summary = finalize_findings_from_execution_plan(findings, execution_plan)

    assert finalized == findings
    assert summary["generated_final_finding_count"] == 0
    assert summary["skipped"] == [{"clause_id": "A38", "reason": "no_plan_evidence_ids"}]
