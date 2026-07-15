from app.engine.coverage import build_engine_coverage_matrix


def test_engine_coverage_matrix_joins_execution_ai_and_scoring_state() -> None:
    matrix = build_engine_coverage_matrix(
        {
            "schema_version": "1.0",
            "clause_count": 2,
            "clauses": [
                {
                    "clause_id": "Q05",
                    "domain": "quality",
                    "title": "Last updated",
                    "reference": "GIGW 3.0 Quality Guideline 5",
                    "implementation_status": "implemented",
                    "primary_method": "rule",
                    "disposition": "ready_for_current_checker",
                    "execution_allowed": True,
                    "final_judgement_allowed": True,
                    "confidence_ceiling": 0.98,
                    "evidence_ids": ["ev_q05"],
                    "required_evidence_channels": ["public_crawl"],
                    "collected_evidence_channels": ["public_crawl"],
                    "missing_evidence_channels": [],
                },
                {
                    "clause_id": "Q01",
                    "domain": "quality",
                    "title": "Visual identity",
                    "reference": "GIGW 3.0 Quality Guideline 1",
                    "implementation_status": "partially_implemented",
                    "primary_method": "vlm",
                    "disposition": "limited_checker_coverage",
                    "execution_allowed": True,
                    "final_judgement_allowed": False,
                    "confidence_ceiling": 0.72,
                    "evidence_ids": ["ev_q01"],
                    "required_evidence_channels": ["screenshot"],
                    "collected_evidence_channels": ["screenshot"],
                    "missing_evidence_channels": [],
                },
            ],
        },
        clause_execution={
            "executed_layers": [
                {"layer": "acquired_evidence", "produced_clause_ids": ["Q05", "Q01"]}
            ]
        },
        engine_assessment={
            "accepted_findings": [{"clause_id": "Q05", "status": "pass"}],
            "rejected_findings": [
                {
                    "clause_id": "Q01",
                    "status": "pass",
                    "reasons": ["final_status_not_allowed"],
                }
            ],
        },
        ai_task_plan={
            "tasks": [
                {
                    "task_id": "task_q01",
                    "clause_id": "Q01",
                    "ai_roles": ["rag_mapping", "vlm_judgement"],
                    "ready_for_ai": True,
                    "blocked_reasons": [],
                    "evidence_ids": ["ev_q01"],
                    "visual_inputs": [{"input_id": "shot_1"}],
                }
            ]
        },
        ai_execution={"abstentions": [{"clause_id": "Q01"}]},
    )

    rows = {row["clause_id"]: row for row in matrix["rows"]}

    assert matrix["clause_count"] == 2
    assert matrix["summary"]["scored_clause_count"] == 1
    assert matrix["summary"]["rejected_clause_count"] == 1
    assert rows["Q05"]["decision_state"] == "scored"
    assert rows["Q05"]["score_included"] is True
    assert rows["Q05"]["has_executor"] is True
    assert rows["Q01"]["decision_state"] == "engine_rejected"
    assert rows["Q01"]["ai_task_id"] == "task_q01"
    assert rows["Q01"]["ai_visual_input_count"] == 1
    assert rows["Q01"]["ai_execution_counts"] == {"abstained": 1}
    assert rows["Q01"]["rejection_reasons"] == ["final_status_not_allowed"]
