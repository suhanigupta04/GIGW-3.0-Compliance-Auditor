from app.ai.task_readiness import build_ai_task_readiness_matrix


def test_ai_task_readiness_matrix_explains_ready_and_blocked_tasks() -> None:
    matrix = build_ai_task_readiness_matrix(
        {
            "schema_version": "1.0",
            "tasks": [
                {
                    "task_id": "task_q09",
                    "clause_id": "Q09",
                    "domain": "quality",
                    "title": "About information",
                    "primary_method": "nlp",
                    "ai_roles": ["rag_mapping", "nlp_judgement", "confidence_scoring"],
                    "ready_for_ai": True,
                    "blocked_reasons": [],
                    "execution_allowed": True,
                    "final_judgement_allowed": False,
                    "allowed_output_statuses": ["abstain", "partial"],
                    "confidence_ceiling": 0.72,
                    "evidence_ids": ["ev_text_1"],
                    "evidence_items": [
                        {
                            "evidence_id": "ev_text_1",
                            "evidence_type": "rendered_text",
                            "source_layer": "rendered_page",
                        }
                    ],
                    "visual_inputs": [],
                    "processing_layers": {
                        "retrieval_grounding": {"enabled": True, "layer": "rag"},
                        "judgement": {"enabled": True, "layer": "nlp"},
                        "confidence": {"enabled": True},
                        "fix_generation": {"enabled": True},
                    },
                    "retrieval_context": {
                        "primary_clause": {
                            "clause_id": "Q09",
                            "gigw_reference": "GIGW 3.0 Quality Guideline 9",
                        }
                    },
                },
                {
                    "task_id": "task_q01",
                    "clause_id": "Q01",
                    "domain": "quality",
                    "title": "Visual identity",
                    "primary_method": "vlm",
                    "ai_roles": ["rag_mapping", "vlm_judgement"],
                    "ready_for_ai": False,
                    "blocked_reasons": ["missing_vlm_screenshot_input"],
                    "execution_allowed": True,
                    "final_judgement_allowed": False,
                    "allowed_output_statuses": ["abstain", "partial"],
                    "confidence_ceiling": 0.68,
                    "evidence_ids": [],
                    "evidence_items": [],
                    "visual_inputs": [],
                    "processing_layers": {
                        "retrieval_grounding": {"enabled": True, "layer": "rag"},
                        "judgement": {"enabled": True, "layer": "vlm"},
                    },
                    "retrieval_context": {"primary_clause": {"clause_id": "Q01"}},
                },
            ],
        }
    )

    rows = {row["clause_id"]: row for row in matrix["rows"]}

    assert matrix["task_count"] == 2
    assert matrix["summary"]["ready_task_count"] == 1
    assert matrix["summary"]["blocked_task_count"] == 1
    assert matrix["summary"]["evidence_bound_task_count"] == 1
    assert matrix["summary"]["visual_task_count"] == 1
    assert rows["Q09"]["readiness_state"] == "ready"
    assert rows["Q09"]["evidence_types"] == ["rendered_text"]
    assert rows["Q09"]["retrieved_primary_reference"] == "GIGW 3.0 Quality Guideline 9"
    assert rows["Q09"]["confidence_layer_requested"] is True
    assert rows["Q01"]["readiness_state"] == "blocked_missing_visual_input"
    assert rows["Q01"]["blocked_reasons"] == ["missing_vlm_screenshot_input"]
