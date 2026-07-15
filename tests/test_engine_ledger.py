from app.engine.ledger import build_audit_engine_ledger


def _execution_plan() -> dict:
    return {
        "schema_version": "1.0",
        "clause_count": 3,
        "clauses": [
            {
                "clause_id": "Q01",
                "domain": "quality",
                "title": "Visual identity",
                "reference": "GIGW 3.0 Quality Guideline 1",
                "implementation_status": "partially_implemented",
                "primary_method": "vlm",
                "execution_allowed": True,
                "final_judgement_allowed": False,
                "allowed_final_statuses": ["fail"],
                "disposition": "limited_checker_coverage",
                "execution_reason": "visual evidence available",
                "required_evidence_channels": ["rendered_page"],
                "collected_evidence_channels": ["rendered_page"],
                "missing_evidence_channels": [],
                "evidence_ids": ["ev_q01"],
                "confidence_ceiling": 0.72,
            },
            {
                "clause_id": "Q05",
                "domain": "quality",
                "title": "Last updated",
                "reference": "GIGW 3.0 Quality Guideline 5",
                "implementation_status": "implemented",
                "primary_method": "rule",
                "execution_allowed": True,
                "final_judgement_allowed": True,
                "allowed_final_statuses": ["pass", "fail"],
                "disposition": "ready_for_current_checker",
                "execution_reason": "page metadata available",
                "required_evidence_channels": ["html_static"],
                "collected_evidence_channels": ["html_static"],
                "missing_evidence_channels": [],
                "evidence_ids": ["ev_q05"],
                "confidence_ceiling": 0.98,
            },
            {
                "clause_id": "L09",
                "domain": "lifecycle",
                "title": "Backend owner evidence",
                "reference": "GIGW 3.0 Lifecycle Guideline 9",
                "implementation_status": "backend_required",
                "primary_method": "backend_review",
                "execution_allowed": False,
                "final_judgement_allowed": False,
                "allowed_final_statuses": [],
                "disposition": "backend_evidence_required",
                "execution_reason": "backend evidence not supplied",
                "required_evidence_channels": ["backend_policy"],
                "collected_evidence_channels": [],
                "missing_evidence_channels": ["backend_policy"],
                "evidence_ids": [],
                "confidence_ceiling": 0.0,
            },
        ],
    }


def test_engine_ledger_explains_scored_rejected_and_blocked_clauses() -> None:
    ledger = build_audit_engine_ledger(
        _execution_plan(),
        {
            "executed_layers": [
                {
                    "layer": "acquired_evidence",
                    "produced_clause_ids": ["Q05"],
                },
                {
                    "layer": "browser_evidence",
                    "produced_clause_ids": ["Q01"],
                },
            ]
        },
        {
            "accepted_findings": [
                {
                    "clause_id": "Q05",
                    "status": "pass",
                }
            ],
            "rejected_findings": [
                {
                    "clause_id": "Q01",
                    "status": "pass",
                    "reasons": ["final_status_not_allowed"],
                }
            ],
        },
        {
            "tasks": [
                {
                    "clause_id": "Q01",
                    "ready_for_ai": True,
                    "blocked_reasons": [],
                    "evidence_ids": ["ev_q01"],
                    "visual_inputs": [{"visual_input_id": "shot_1"}],
                    "allowed_output_statuses": ["abstain", "partial", "fail"],
                }
            ]
        },
        {
            "abstentions": [
                {
                    "clause_id": "Q01",
                    "status": "abstain",
                }
            ]
        },
    )

    rows = {row["clause_id"]: row for row in ledger["rows"]}

    assert ledger["clause_count"] == 3
    assert ledger["summary"]["scored_clause_count"] == 1
    assert ledger["summary"]["rejected_clause_count"] == 1
    assert rows["Q05"]["decision_state"] == "scored"
    assert rows["Q05"]["deterministic_layers"] == ["acquired_evidence"]
    assert rows["Q01"]["decision_state"] == "engine_rejected"
    assert rows["Q01"]["rejection_reasons"] == ["final_status_not_allowed"]
    assert rows["Q01"]["ai_ready"] is True
    assert rows["Q01"]["ai_visual_input_count"] == 1
    assert rows["Q01"]["ai_abstention_count"] == 1
    assert rows["L09"]["decision_state"] == "backend_evidence_required"
    assert rows["L09"]["missing_evidence_channels"] == ["backend_policy"]
