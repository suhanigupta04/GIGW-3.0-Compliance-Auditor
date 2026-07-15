from app.ai.review import build_ai_review_observations


def _ai_finding() -> dict:
    return {
        "finding_id": "ai_fd_1",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "About information",
        "status": "partial",
        "method": "nlp",
        "confidence": 0.6,
        "reference": "GIGW 3.0 Quality Guideline 9",
        "evidence": "Bounded AI observation.",
        "evidence_locations": [{"evidence_id": "ev_1"}],
        "metadata": {
            "ai_task_id": "task_q09",
            "ai_roles": ["rag_mapping", "nlp_judgement"],
            "model_name": "local_rag_catalog_grounded_text_signal_v1",
        },
    }


def test_ai_review_observations_preserve_blocked_valid_ai_findings() -> None:
    finding = _ai_finding()

    result = build_ai_review_observations(
        {"accepted_findings": [finding], "abstentions": [], "rejected_outputs": []},
        {
            "accepted_findings": [],
            "blocked_findings": [
                {
                    "clause_id": "Q09",
                    "status": "partial",
                    "ai_task_id": "task_q09",
                    "blocked_layers": ["nlp_judgement"],
                    "reasons": [
                        "ai_layer_not_ready_for_scoring",
                        "nlp_judgement_not_ready_for_scoring",
                    ],
                    "finding": finding,
                }
            ],
        },
        {
            "summary": {
                "ready_layer_count": 0,
                "blocked_layer_ids": ["rag_mapping", "nlp_judgement"],
            }
        },
    )

    observation = result["observations"][0]

    assert result["summary"]["validated_ai_finding_count"] == 1
    assert result["summary"]["blocked_from_scoring_count"] == 1
    assert result["summary"]["accepted_for_scoring_count"] == 0
    assert observation["scoring_state"] == "blocked_from_scoring"
    assert observation["blocked_layers"] == ["nlp_judgement"]
    assert observation["finding"]["clause_id"] == "Q09"
    assert observation["finding"]["model_name"] == "local_rag_catalog_grounded_text_signal_v1"
    assert "benchmark readiness" in result["summary"]["review_note"]


def test_ai_review_observations_include_abstentions_and_rejections() -> None:
    result = build_ai_review_observations(
        {
            "accepted_findings": [],
            "abstentions": [
                {
                    "task_id": "task_a",
                    "clause_id": "A01",
                    "reasons": ["insufficient evidence"],
                }
            ],
            "rejected_outputs": [
                {
                    "task_id": "task_b",
                    "clause_id": "Q01",
                    "reasons": ["candidate cites invented evidence"],
                }
            ],
        },
        {"accepted_findings": [], "blocked_findings": []},
    )

    assert result["summary"]["observation_count"] == 2
    assert result["summary"]["abstention_count"] == 1
    assert result["summary"]["rejected_output_count"] == 1
    assert result["summary"]["scoring_state_counts"] == {
        "not_a_finding": 1,
        "invalid_output": 1,
    }
