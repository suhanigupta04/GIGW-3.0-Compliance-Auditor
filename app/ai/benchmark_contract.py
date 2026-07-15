from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.ai.validator import validate_ai_candidate


@dataclass(frozen=True)
class BenchmarkCaseContractResult:
    case_id: str
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def _as_string_set(value: Any) -> set[str]:
    if value is None:
        return set()
    if not isinstance(value, list):
        return {str(value)}
    return {str(item) for item in value}


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _check_required_task_fields(task: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required_fields = [
        "task_id",
        "clause_id",
        "reference",
        "allowed_output_statuses",
        "confidence_ceiling",
        "evidence_ids",
    ]
    for field_name in required_fields:
        if field_name not in task:
            errors.append(f"task missing required field {field_name!r}.")
    if "allowed_output_statuses" in task and not isinstance(
        task.get("allowed_output_statuses"), list
    ):
        errors.append("task field 'allowed_output_statuses' must be a list.")
    if "evidence_ids" in task and not isinstance(task.get("evidence_ids"), list):
        errors.append("task field 'evidence_ids' must be a list.")
    if task.get("primary_method") == "vlm" or "vlm_judgement" in set(task.get("ai_roles") or []):
        if "visual_inputs" not in task:
            errors.append("visual task missing required field 'visual_inputs'.")
        elif not isinstance(task.get("visual_inputs"), list):
            errors.append("visual task field 'visual_inputs' must be a list.")
        rubric = task.get("judgement_rubric")
        if not isinstance(rubric, dict):
            errors.append("visual task missing required object field 'judgement_rubric'.")
        elif not str(rubric.get("rubric_id") or "").strip():
            errors.append("visual task judgement_rubric.rubric_id is required.")
    if "confidence_ceiling" in task and not _is_number(task.get("confidence_ceiling")):
        errors.append("task field 'confidence_ceiling' must be a number.")
    return errors


def validate_benchmark_case_contract(case: dict[str, Any]) -> BenchmarkCaseContractResult:
    """Validate that a benchmark case is internally consistent with its AI task."""

    case_id = str(case.get("case_id") or "")
    errors: list[str] = []
    warnings: list[str] = []

    task = case.get("task")
    expectation = case.get("expectation")
    candidate = case.get("candidate")

    if not case_id:
        errors.append("case_id is required.")
    if not isinstance(task, dict):
        errors.append("task must be an object.")
        task = {}
    if not isinstance(expectation, dict):
        errors.append("expectation must be an object.")
        expectation = {}
    if candidate is not None and not isinstance(candidate, dict):
        errors.append("candidate must be an object when present.")
        candidate = None

    errors.extend(_check_required_task_fields(task))

    expected_valid = bool(expectation.get("expected_valid", True))
    expected_status = str(expectation.get("expected_status") or "").strip().lower()
    allowed_statuses = {str(status) for status in task.get("allowed_output_statuses") or []}
    if expected_valid and not expected_status:
        errors.append("expectation.expected_status is required when expected_valid is true.")
    if expected_status and expected_status not in allowed_statuses:
        errors.append(
            f"expectation.expected_status {expected_status!r} is not allowed by task."
        )

    task_evidence_ids = _as_string_set(task.get("evidence_ids"))
    required_evidence_ids = _as_string_set(expectation.get("required_evidence_ids"))
    missing_required_ids = sorted(required_evidence_ids - task_evidence_ids)
    if missing_required_ids:
        errors.append(
            "expectation.required_evidence_ids not present in task: "
            + ", ".join(missing_required_ids)
        )
    forbidden_evidence_ids = _as_string_set(expectation.get("forbidden_evidence_ids"))
    unknown_forbidden_ids = sorted(forbidden_evidence_ids - task_evidence_ids)
    if unknown_forbidden_ids:
        errors.append(
            "expectation.forbidden_evidence_ids not present in task: "
            + ", ".join(unknown_forbidden_ids)
        )
    if expected_status == "abstain" and required_evidence_ids:
        errors.append("abstain expectations must not require evidence IDs.")

    task_visual_input_ids = {
        str(visual_input.get("input_id"))
        for visual_input in task.get("visual_inputs") or []
        if isinstance(visual_input, dict) and visual_input.get("input_id")
    }
    required_visual_input_ids = _as_string_set(expectation.get("required_visual_input_ids"))
    missing_required_visual_ids = sorted(required_visual_input_ids - task_visual_input_ids)
    if missing_required_visual_ids:
        errors.append(
            "expectation.required_visual_input_ids not present in task: "
            + ", ".join(missing_required_visual_ids)
        )
    forbidden_visual_input_ids = _as_string_set(expectation.get("forbidden_visual_input_ids"))
    unknown_forbidden_visual_ids = sorted(forbidden_visual_input_ids - task_visual_input_ids)
    if unknown_forbidden_visual_ids:
        errors.append(
            "expectation.forbidden_visual_input_ids not present in task: "
            + ", ".join(unknown_forbidden_visual_ids)
        )
    if expected_status == "abstain" and required_visual_input_ids:
        errors.append("abstain expectations must not require visual input IDs.")

    min_confidence = expectation.get("min_confidence")
    max_confidence = expectation.get("max_confidence")
    confidence_ceiling = task.get("confidence_ceiling")
    if min_confidence is not None and not _is_number(min_confidence):
        errors.append("expectation.min_confidence must be a number.")
    if max_confidence is not None and not _is_number(max_confidence):
        errors.append("expectation.max_confidence must be a number.")
    if _is_number(min_confidence) and _is_number(max_confidence):
        if float(min_confidence) > float(max_confidence):
            errors.append("expectation.min_confidence cannot exceed max_confidence.")
    if _is_number(max_confidence) and _is_number(confidence_ceiling):
        if float(max_confidence) > float(confidence_ceiling):
            errors.append(
                "expectation.max_confidence cannot exceed task confidence_ceiling."
            )

    if candidate is not None and not errors:
        candidate_validation = validate_ai_candidate(candidate, task)
        if candidate_validation.valid != expected_valid:
            errors.append(
                "candidate validity does not match expectation.expected_valid."
            )
        warnings.extend(candidate_validation.warnings)
        if not candidate_validation.valid and expected_valid:
            errors.extend(candidate_validation.errors)

    return BenchmarkCaseContractResult(
        case_id=case_id or "unknown",
        valid=not errors,
        errors=errors,
        warnings=warnings,
    )


def validate_benchmark_contract(cases: list[dict[str, Any]]) -> dict[str, Any]:
    results = [validate_benchmark_case_contract(case) for case in cases]
    invalid_case_ids = [result.case_id for result in results if not result.valid]
    return {
        "valid": not invalid_case_ids,
        "case_count": len(results),
        "invalid_case_count": len(invalid_case_ids),
        "invalid_case_ids": invalid_case_ids,
        "results": [result.to_dict() for result in results],
    }
