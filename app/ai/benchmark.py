from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.ai.contracts import AIValidationResult
from app.ai.validator import validate_ai_candidate


@dataclass(frozen=True)
class AIBenchmarkResult:
    """Evaluation result for one reviewed AI benchmark case."""

    case_id: str
    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    validation: AIValidationResult | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "passed": self.passed,
            "errors": self.errors,
            "warnings": self.warnings,
            "validation": self.validation.to_dict() if self.validation else None,
        }


def _as_string_set(value: Any) -> set[str]:
    if value is None:
        return set()
    if not isinstance(value, list):
        return {str(value)}
    return {str(item) for item in value}


def evaluate_candidate_expectation(
    *,
    case_id: str,
    candidate: dict[str, Any],
    task: dict[str, Any],
    expectation: dict[str, Any],
) -> AIBenchmarkResult:
    """Compare one model candidate with a reviewed expected outcome."""

    validation = validate_ai_candidate(candidate, task)
    errors: list[str] = []
    warnings: list[str] = list(validation.warnings)

    expected_valid = bool(expectation.get("expected_valid", True))
    if validation.valid != expected_valid:
        errors.append(
            f"validity mismatch: expected {expected_valid}, got {validation.valid}."
        )

    if not validation.valid:
        if expected_valid:
            errors.extend(validation.errors)
        return AIBenchmarkResult(
            case_id=case_id,
            passed=not errors,
            errors=errors,
            warnings=warnings,
            validation=validation,
        )

    normalized = validation.normalized
    expected_status = expectation.get("expected_status")
    if expected_status and normalized.get("status") != expected_status:
        errors.append(
            f"status mismatch: expected {expected_status!r}, got {normalized.get('status')!r}."
        )

    required_ids = _as_string_set(expectation.get("required_evidence_ids"))
    cited_ids = set(normalized.get("evidence_ids") or [])
    missing_ids = sorted(required_ids - cited_ids)
    if missing_ids:
        errors.append("missing required evidence_ids: " + ", ".join(missing_ids))

    forbidden_ids = _as_string_set(expectation.get("forbidden_evidence_ids"))
    unexpected_ids = sorted(forbidden_ids & cited_ids)
    if unexpected_ids:
        errors.append("cited forbidden evidence_ids: " + ", ".join(unexpected_ids))

    required_visual_input_ids = _as_string_set(expectation.get("required_visual_input_ids"))
    cited_visual_input_ids = set(normalized.get("visual_input_ids") or [])
    missing_visual_input_ids = sorted(required_visual_input_ids - cited_visual_input_ids)
    if missing_visual_input_ids:
        errors.append("missing required visual_input_ids: " + ", ".join(missing_visual_input_ids))

    forbidden_visual_input_ids = _as_string_set(expectation.get("forbidden_visual_input_ids"))
    unexpected_visual_input_ids = sorted(forbidden_visual_input_ids & cited_visual_input_ids)
    if unexpected_visual_input_ids:
        errors.append("cited forbidden visual_input_ids: " + ", ".join(unexpected_visual_input_ids))

    confidence = float(normalized.get("confidence") or 0.0)
    min_confidence = expectation.get("min_confidence")
    max_confidence = expectation.get("max_confidence")
    if min_confidence is not None and confidence < float(min_confidence):
        errors.append(
            f"confidence below expected minimum: {confidence} < {float(min_confidence)}."
        )
    if max_confidence is not None and confidence > float(max_confidence):
        errors.append(
            f"confidence above expected maximum: {confidence} > {float(max_confidence)}."
        )

    reasoning = str(normalized.get("reasoning_summary") or "").lower()
    required_terms = [
        str(term).lower()
        for term in expectation.get("required_reasoning_terms") or []
    ]
    missing_terms = [term for term in required_terms if term not in reasoning]
    if missing_terms:
        errors.append("reasoning missing required terms: " + ", ".join(missing_terms))

    return AIBenchmarkResult(
        case_id=case_id,
        passed=not errors,
        errors=errors,
        warnings=warnings,
        validation=validation,
    )


REVIEWED_STATUS = "reviewed"


def _validate_benchmark_case(
    case: dict[str, Any],
    *,
    index: int,
    require_reviewed: bool,
    require_candidate: bool,
) -> None:
    required_fields = ["case_id", "task", "expectation"]
    if require_candidate:
        required_fields.append("candidate")

    for field_name in required_fields:
        if field_name not in case:
            raise ValueError(f"Benchmark case {index} missing required field {field_name!r}.")

    object_fields = ["task", "expectation"]
    if "candidate" in case:
        object_fields.append("candidate")

    for field_name in object_fields:
        if not isinstance(case[field_name], dict):
            raise ValueError(f"Benchmark case {index} field {field_name!r} must be an object.")

    review_status = str(case.get("review_status") or "").strip().lower()
    if require_reviewed and review_status != REVIEWED_STATUS:
        case_id = case.get("case_id")
        raise ValueError(
            f"Benchmark case {index} ({case_id!r}) is not reviewed. "
            "Set review_status to 'reviewed' after human review, or run with "
            "allow_unreviewed=True for debugging only."
        )


def load_benchmark_cases(
    path: str | Path,
    *,
    require_reviewed: bool = True,
    require_candidate: bool = True,
) -> list[dict[str, Any]]:
    """Load AI benchmark cases from a JSON file, requiring review by default."""

    benchmark_path = Path(path)
    payload = json.loads(benchmark_path.read_text(encoding="utf-8"))
    cases = payload.get("cases") if isinstance(payload, dict) else payload
    if not isinstance(cases, list):
        raise ValueError("AI benchmark file must contain a list or a {'cases': [...]} object.")

    validated_cases: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()
    for index, case in enumerate(cases, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"Benchmark case {index} must be an object.")
        _validate_benchmark_case(
            case,
            index=index,
            require_reviewed=require_reviewed,
            require_candidate=require_candidate,
        )
        case_id = str(case["case_id"])
        if case_id in seen_case_ids:
            raise ValueError(f"Duplicate benchmark case_id: {case_id}")
        seen_case_ids.add(case_id)
        validated_cases.append(case)
    return validated_cases


def evaluate_benchmark_cases(cases: list[dict[str, Any]]) -> list[AIBenchmarkResult]:
    """Evaluate reviewed benchmark cases already loaded into memory."""

    return [
        evaluate_candidate_expectation(
            case_id=str(case["case_id"]),
            task=case["task"],
            candidate=case["candidate"],
            expectation=case["expectation"],
        )
        for case in cases
    ]


def summarize_benchmark_results(results: list[AIBenchmarkResult]) -> dict[str, Any]:
    total = len(results)
    passed = sum(1 for result in results if result.passed)
    failed = total - passed
    return {
        "total_cases": total,
        "passed_cases": passed,
        "failed_cases": failed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "failed_case_ids": [result.case_id for result in results if not result.passed],
    }
