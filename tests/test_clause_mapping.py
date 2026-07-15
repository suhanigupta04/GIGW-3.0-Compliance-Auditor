from app.engine.clause_mapping import build_official_clause_mapping


def test_official_clause_mapping_accounts_for_all_catalog_clauses() -> None:
    execution_plan = {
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
                "allowed_final_statuses": ["pass", "fail"],
                "required_evidence_channels": ["public_crawl"],
                "collected_evidence_channels": ["public_crawl"],
                "missing_evidence_channels": [],
                "evidence_ids": ["ev_q05"],
            },
        ],
    }
    mapping = build_official_clause_mapping(
        execution_plan,
        evidence_graph={
            "clause_evidence_links": [
                {"clause_id": "Q05", "evidence_ids": ["ev_q05"]}
            ]
        },
        clause_execution={
            "executed_layers": [
                {"layer": "acquired_evidence", "produced_clause_ids": ["Q05"]}
            ]
        },
        engine_assessment={
            "accepted_findings": [{"clause_id": "Q05", "status": "pass"}],
            "rejected_findings": [],
        },
        ai_task_plan={
            "tasks": [
                {
                    "task_id": "task_q05",
                    "clause_id": "Q05",
                    "ready_for_ai": True,
                    "ai_roles": ["rag_mapping"],
                    "allowed_output_statuses": ["partial"],
                }
            ]
        },
        ai_execution={"abstentions": [{"clause_id": "Q05"}]},
    )

    rows = {row["clause_id"]: row for row in mapping["rows"]}

    assert mapping["official_clause_count"] == 88
    assert mapping["mapped_clause_count"] == 88
    assert mapping["valid"] is False
    assert "Execution plan missing official clauses" in mapping["errors"][0]
    assert rows["Q05"]["official_statement"]
    assert rows["Q05"]["matrix_implementation_status"] == "implemented"
    assert rows["Q05"]["evidence_ids"] == ["ev_q05"]
    assert rows["Q05"]["executed_layers"] == ["acquired_evidence"]
    assert rows["Q05"]["accepted_statuses"] == ["pass"]
    assert rows["Q05"]["score_included"] is True
    assert rows["Q05"]["mapping_status"] == "scored_final"
    assert rows["Q05"]["ai_task_id"] == "task_q05"
    assert rows["Q05"]["ai_execution_counts"] == {"abstained": 1}


def test_official_clause_mapping_rejects_unknown_clause_inputs() -> None:
    mapping = build_official_clause_mapping(
        {"clauses": []},
        evidence_graph={
            "clause_evidence_links": [
                {"clause_id": "NOPE", "evidence_ids": ["ev_unknown"]}
            ]
        },
    )

    assert mapping["valid"] is False
    assert any("NOPE" in error for error in mapping["errors"])
