from app.pipeline.foundation_acceptance import validate_foundation


def test_foundation_acceptance_gate_passes() -> None:
    result = validate_foundation()

    assert result.valid is True
    assert result.errors == []
    assert result.checks["catalog"]["clause_count"] == 88
    assert result.checks["automation_matrix"]["entry_count"] == 88
    assert result.checks["foundation_inventory"]["valid"] is True
    assert result.checks["foundation_inventory"]["summary"]["layer_count"] == 6
    assert result.checks["clause_executor_registry"]["valid"] is True
    assert result.checks["clause_executor_registry"]["summary"]["executable_clause_count"] < 88
    assert result.checks["local_nlp_profiles"]["valid"] is True
    assert result.checks["local_nlp_profiles"]["summary"]["nlp_matrix_clause_count"] == 21
    assert result.checks["local_nlp_profiles"]["summary"]["missing_nlp_profile_clause_ids"] == []
    assert result.checks["representative_evidence_graph"]["valid"] is True
    assert result.checks["representative_execution_plan"]["valid"] is True
    assert result.checks["representative_execution_plan"]["clause_count"] == 88
    assert result.checks["representative_ai_task_plan"]["task_count"] > 0
    assert result.checks["representative_ai_task_plan"]["ready_task_count"] > 0
    assert result.checks["representative_ai_execution"]["accepted_finding_count"] > 0
    assert (
        result.checks["representative_ai_scoring_gate"][
            "scoring_accepted_ai_finding_count"
        ]
        > 0
    )
    assert (
        result.checks["representative_processing_engine"][
            "final_gigw_score_publishable"
        ]
        is False
    )
    assert result.checks["representative_engine_decision_validation"]["valid"] is True
    assert result.checks["representative_engine_assessment"]["official_clause_count"] == 88
    assert (
        result.checks["representative_evidence_completeness"]["clause_count"]
        == 88
    )
