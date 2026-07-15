from app.knowledge.evidence_capability import assess_evidence_capability


def test_assess_evidence_capability_covers_all_matrix_entries() -> None:
    assessment = assess_evidence_capability()

    assert assessment.valid is True
    assert assessment.summary["clause_count"] == 88
    assert sum(assessment.summary["support_counts"].values()) == 88
    assert assessment.summary["support_counts"]["partial_with_gaps"] > 0
    assert assessment.summary["channel_status_counts"]["implemented"] > 0
    assert assessment.summary["channel_status_counts"]["missing"] > 0
    assert assessment.summary["stage_channel_status_counts"]["acquisition"]["implemented"] > 0
    assert assessment.summary["stage_channel_status_counts"]["processing"]["implemented"] > 0
    assert assessment.summary["stage_channel_status_counts"]["future_model_layer"]["missing"] > 0
    assert assessment.summary["stage_channel_status_counts"]["optional_backend"]["missing"] > 0
    assert assessment.summary["acquisition_boundary_note"]


def test_assess_evidence_capability_flags_unknown_channel() -> None:
    assessment = assess_evidence_capability(
        {
            "entries": [
                {
                    "clause_id": "QX",
                    "implementation_status": "planned",
                    "primary_method": "rule",
                    "evidence_channels": ["unknown_channel"],
                }
            ]
        }
    )

    assert assessment.valid is False
    assert "Unknown evidence channel 'unknown_channel' for QX." in assessment.errors
    assert assessment.entries[0]["current_evidence_support"] == "missing"


def test_tool_result_capability_reflects_integrated_axe_runtime() -> None:
    assessment = assess_evidence_capability(
        {
            "entries": [
                {
                    "clause_id": "AX",
                    "implementation_status": "partially_implemented",
                    "primary_method": "accessibility_engine",
                    "evidence_channels": ["tool_result"],
                }
            ]
        }
    )

    assert assessment.valid is True
    assert assessment.entries[0]["current_evidence_support"] == "implemented"
    assert assessment.entries[0]["evidence_channels"][0]["status"] == "implemented"


def test_rag_clause_context_capability_reflects_local_grounding_layer() -> None:
    assessment = assess_evidence_capability(
        {
            "entries": [
                {
                    "clause_id": "Q09",
                    "implementation_status": "partially_implemented",
                    "primary_method": "nlp",
                    "evidence_channels": ["rag_clause_context"],
                }
            ]
        }
    )

    assert assessment.valid is True
    assert assessment.entries[0]["current_evidence_support"] == "implemented"
    assert assessment.entries[0]["evidence_channels"][0]["stage"] == "processing"
    assert "local RAG grounding" in assessment.entries[0]["evidence_channels"][0]["notes"]
