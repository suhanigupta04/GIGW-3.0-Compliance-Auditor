from __future__ import annotations

from app.ai.benchmark_contract import (
    validate_benchmark_case_contract,
    validate_benchmark_contract,
)


def _task() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "Homepage title",
        "severity": "medium",
        "primary_method": "nlp",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "allowed_output_statuses": ["partial", "abstain"],
        "allowed_final_statuses": [],
        "final_judgement_allowed": False,
        "execution_allowed": True,
        "confidence_ceiling": 0.55,
        "evidence_ids": ["ev:title"],
        "evidence_items": [],
        "ai_roles": ["nlp"],
        "limitations": [],
    }


def _candidate(**overrides: object) -> dict:
    candidate = {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 9",
        "evidence_ids": ["ev:title"],
        "reasoning_summary": "The title evidence is present.",
    }
    candidate.update(overrides)
    return candidate


def _visual_task() -> dict:
    task = _task()
    task.update(
        {
            "task_id": "ai:Q01:homepage",
            "clause_id": "Q01",
            "title": "Government emblem/logo prominently displayed",
            "primary_method": "vlm",
            "reference": "GIGW 3.0 Quality Guideline 1",
            "ai_roles": ["vlm_judgement"],
            "judgement_rubric": {
                "rubric_id": "q01_government_visual_identity_v1",
                "judgement_layer": "vlm",
            },
            "visual_inputs": [
                {
                    "input_id": "vlm_input_001",
                    "page_url": "https://example.gov.in/",
                    "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                }
            ],
        }
    )
    return task


def _visual_candidate(**overrides: object) -> dict:
    candidate = {
        "task_id": "ai:Q01:homepage",
        "clause_id": "Q01",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 1",
        "evidence_ids": ["ev:title"],
        "visual_input_ids": ["vlm_input_001"],
        "reasoning_summary": "The homepage screenshot is available for bounded visual review.",
    }
    candidate.update(overrides)
    return candidate


def _case(**overrides: object) -> dict:
    case = {
        "case_id": "case-q09",
        "review_status": "reviewed",
        "task": _task(),
        "candidate": _candidate(),
        "expectation": {
            "expected_valid": True,
            "expected_status": "partial",
            "required_evidence_ids": ["ev:title"],
            "max_confidence": 0.55,
        },
    }
    case.update(overrides)
    return case


def test_validate_benchmark_case_contract_accepts_consistent_case() -> None:
    result = validate_benchmark_case_contract(_case())

    assert result.valid
    assert result.errors == []


def test_validate_benchmark_case_contract_rejects_impossible_expectation() -> None:
    result = validate_benchmark_case_contract(
        _case(
            expectation={
                "expected_valid": True,
                "expected_status": "pass",
                "required_evidence_ids": ["ev:missing"],
                "forbidden_evidence_ids": ["ev:other"],
                "min_confidence": 0.6,
                "max_confidence": 0.7,
            }
        )
    )

    assert not result.valid
    assert "expectation.expected_status 'pass' is not allowed by task." in result.errors
    assert (
        "expectation.required_evidence_ids not present in task: ev:missing"
        in result.errors
    )
    assert (
        "expectation.forbidden_evidence_ids not present in task: ev:other"
        in result.errors
    )
    assert (
        "expectation.max_confidence cannot exceed task confidence_ceiling."
        in result.errors
    )


def test_validate_benchmark_case_contract_rejects_abstain_with_required_evidence() -> None:
    result = validate_benchmark_case_contract(
        _case(
            candidate=_candidate(status="abstain", confidence=0.0, evidence_ids=[]),
            expectation={
                "expected_valid": True,
                "expected_status": "abstain",
                "required_evidence_ids": ["ev:title"],
            },
        )
    )

    assert not result.valid
    assert "abstain expectations must not require evidence IDs." in result.errors


def test_validate_benchmark_case_contract_rejects_candidate_validity_mismatch() -> None:
    result = validate_benchmark_case_contract(
        _case(
            candidate=_candidate(evidence_ids=["ev:unknown"]),
            expectation={"expected_valid": True, "expected_status": "partial"},
        )
    )

    assert not result.valid
    assert "candidate validity does not match expectation.expected_valid." in result.errors


def test_validate_benchmark_case_contract_accepts_visual_input_expectation() -> None:
    result = validate_benchmark_case_contract(
        _case(
            case_id="case-q01-visual",
            task=_visual_task(),
            candidate=_visual_candidate(),
            expectation={
                "expected_valid": True,
                "expected_status": "partial",
                "required_evidence_ids": ["ev:title"],
                "required_visual_input_ids": ["vlm_input_001"],
                "max_confidence": 0.55,
            },
        )
    )

    assert result.valid
    assert result.errors == []


def test_validate_benchmark_case_contract_rejects_unknown_visual_input_expectation() -> None:
    result = validate_benchmark_case_contract(
        _case(
            case_id="case-q01-visual-invalid",
            task=_visual_task(),
            candidate=_visual_candidate(),
            expectation={
                "expected_valid": True,
                "expected_status": "partial",
                "required_visual_input_ids": ["vlm_input_missing"],
            },
        )
    )

    assert not result.valid
    assert (
        "expectation.required_visual_input_ids not present in task: vlm_input_missing"
        in result.errors
    )


def test_validate_benchmark_case_contract_rejects_visual_task_without_rubric() -> None:
    task = _visual_task()
    task.pop("judgement_rubric")

    result = validate_benchmark_case_contract(
        _case(
            case_id="case-q01-visual-no-rubric",
            task=task,
            candidate=_visual_candidate(),
            expectation={
                "expected_valid": True,
                "expected_status": "partial",
                "required_visual_input_ids": ["vlm_input_001"],
            },
        )
    )

    assert not result.valid
    assert "visual task missing required object field 'judgement_rubric'." in result.errors


def test_validate_benchmark_contract_summarizes_invalid_cases() -> None:
    result = validate_benchmark_contract(
        [
            _case(case_id="valid"),
            _case(case_id="invalid", expectation={"expected_status": "pass"}),
        ]
    )

    assert result["valid"] is False
    assert result["case_count"] == 2
    assert result["invalid_case_count"] == 1
    assert result["invalid_case_ids"] == ["invalid"]
