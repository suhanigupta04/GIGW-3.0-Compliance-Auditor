from app.ai.response_schema import (
    build_candidate_response_schema,
    validate_candidate_against_response_schema,
)


def _task() -> dict:
    return {
        "task_id": "ai_task_q09",
        "clause_id": "Q09",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.72,
        "evidence_ids": ["ev_1", "ev_2"],
    }


def _visual_task() -> dict:
    return {
        **_task(),
        "task_id": "ai_task_q01",
        "clause_id": "Q01",
        "reference": "GIGW 3.0 Quality Guideline 1",
        "primary_method": "vlm",
        "ai_roles": ["vlm_judgement"],
        "visual_inputs": [
            {
                "input_id": "vlm_input_001",
                "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
            }
        ],
    }


def test_response_schema_constrains_task_status_confidence_and_evidence_ids() -> None:
    schema = build_candidate_response_schema(_task())

    assert schema["properties"]["task_id"]["const"] == "ai_task_q09"
    assert schema["properties"]["clause_id"]["const"] == "Q09"
    assert schema["properties"]["reference"]["const"] == "GIGW 3.0 Quality Guideline 9"
    assert schema["properties"]["status"]["enum"] == ["abstain", "partial"]
    assert schema["properties"]["confidence"]["maximum"] == 0.72
    assert schema["properties"]["evidence_ids"]["items"]["enum"] == ["ev_1", "ev_2"]


def test_response_schema_validator_accepts_valid_candidate() -> None:
    schema = build_candidate_response_schema(_task())
    errors = validate_candidate_against_response_schema(
        {
            "task_id": "ai_task_q09",
            "clause_id": "Q09",
            "status": "partial",
            "confidence": 0.7,
            "reference": "GIGW 3.0 Quality Guideline 9",
            "evidence_ids": ["ev_1"],
            "reasoning_summary": "Evidence supports only a bounded observation.",
        },
        schema,
    )

    assert errors == []


def test_response_schema_validator_rejects_unsafe_candidate_shape() -> None:
    schema = build_candidate_response_schema(_task())
    errors = validate_candidate_against_response_schema(
        {
            "task_id": "wrong_task",
            "clause_id": "Q09",
            "status": "pass",
            "confidence": 0.9,
            "reference": "Wrong reference",
            "evidence_ids": ["ev_missing", "ev_missing"],
            "reasoning_summary": "",
        },
        schema,
    )

    assert "task_id must match the task schema." in errors
    assert "reference must match the task schema." in errors
    assert "status is not allowed by the AI response schema." in errors
    assert "confidence is outside the AI response schema range." in errors
    assert "evidence_ids must be unique in the AI response schema." in errors
    assert any("outside the AI response schema" in error for error in errors)
    assert "reasoning_summary must be a non-empty string in the AI response schema." in errors


def test_response_schema_validator_requires_evidence_for_non_abstain() -> None:
    schema = build_candidate_response_schema(_task())
    errors = validate_candidate_against_response_schema(
        {
            "task_id": "ai_task_q09",
            "clause_id": "Q09",
            "status": "partial",
            "confidence": 0.2,
            "reference": "GIGW 3.0 Quality Guideline 9",
            "evidence_ids": [],
            "reasoning_summary": "No citation.",
        },
        schema,
    )

    assert "non-abstain AI response must cite at least one evidence_id." in errors


def test_response_schema_constrains_visual_input_ids_for_vlm_tasks() -> None:
    schema = build_candidate_response_schema(_visual_task())

    assert "visual_input_ids" in schema["required"]
    assert schema["properties"]["visual_input_ids"]["items"]["enum"] == ["vlm_input_001"]

    errors = validate_candidate_against_response_schema(
        {
            "task_id": "ai_task_q01",
            "clause_id": "Q01",
            "status": "partial",
            "confidence": 0.5,
            "reference": "GIGW 3.0 Quality Guideline 1",
            "evidence_ids": ["ev_1"],
            "visual_input_ids": [],
            "reasoning_summary": "Visual observation without screenshot citation.",
        },
        schema,
    )

    assert "non-abstain visual AI response must cite at least one visual_input_id." in errors


def test_response_schema_rejects_unknown_visual_input_id() -> None:
    schema = build_candidate_response_schema(_visual_task())
    errors = validate_candidate_against_response_schema(
        {
            "task_id": "ai_task_q01",
            "clause_id": "Q01",
            "status": "partial",
            "confidence": 0.5,
            "reference": "GIGW 3.0 Quality Guideline 1",
            "evidence_ids": ["ev_1"],
            "visual_input_ids": ["made_up_screenshot"],
            "reasoning_summary": "Visual observation with invented screenshot citation.",
        },
        schema,
    )

    assert any("visual_input_ids contains values outside" in error for error in errors)
