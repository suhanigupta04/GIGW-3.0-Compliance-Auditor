from __future__ import annotations

from hashlib import sha256
from typing import Any

from app.ai.contracts import AIAuditTask, AIValidationResult
from app.ai.response_schema import (
    build_candidate_response_schema,
    validate_candidate_against_response_schema,
)


FINAL_STATUSES = {"pass", "fail", "not_applicable"}
BOUNDED_STATUSES = {"partial"}
NON_FINDING_STATUSES = {"abstain"}


def _task_from_dict(task: AIAuditTask | dict[str, Any]) -> dict[str, Any]:
    if isinstance(task, AIAuditTask):
        return task.to_dict()
    return task


def _normalize_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(candidate)
    normalized["status"] = str(candidate.get("status") or "").strip().lower()
    normalized["clause_id"] = str(candidate.get("clause_id") or "").strip()
    normalized["task_id"] = str(candidate.get("task_id") or "").strip()
    normalized["reference"] = str(candidate.get("reference") or "").strip()
    evidence_ids = candidate.get("evidence_ids") or []
    normalized["evidence_ids"] = [str(evidence_id) for evidence_id in evidence_ids]
    visual_input_ids = candidate.get("visual_input_ids") or []
    normalized["visual_input_ids"] = [str(input_id) for input_id in visual_input_ids]
    return normalized


def validate_ai_candidate(
    candidate: dict[str, Any],
    task: AIAuditTask | dict[str, Any],
) -> AIValidationResult:
    """Validate a model answer against the exact task packet it was given."""

    task_record = _task_from_dict(task)
    normalized = _normalize_candidate(candidate)
    errors: list[str] = validate_candidate_against_response_schema(
        normalized,
        build_candidate_response_schema(task_record),
    )
    warnings: list[str] = []

    if normalized["task_id"] != task_record.get("task_id"):
        errors.append("task_id does not match the AI task.")
    if normalized["clause_id"] != task_record.get("clause_id"):
        errors.append("clause_id does not match the AI task.")
    if normalized["reference"] != task_record.get("reference"):
        errors.append("reference does not match the official GIGW task reference.")

    status = normalized["status"]
    allowed_statuses = set(task_record.get("allowed_output_statuses") or [])
    if status not in allowed_statuses:
        errors.append(f"status {status!r} is not allowed for this AI task.")

    confidence = normalized.get("confidence")
    ceiling = task_record.get("confidence_ceiling")
    if not isinstance(confidence, int | float) or isinstance(confidence, bool):
        errors.append("confidence must be a number.")
    elif not 0 <= float(confidence) <= float(ceiling or 0.0):
        errors.append("confidence exceeds the task confidence ceiling.")

    cited_ids = set(normalized["evidence_ids"])
    allowed_ids = set(task_record.get("evidence_ids") or [])
    unknown_ids = sorted(cited_ids - allowed_ids)
    if unknown_ids:
        errors.append("candidate cites evidence IDs that were not in the task: " + ", ".join(unknown_ids))

    cited_visual_input_ids = set(normalized["visual_input_ids"])
    allowed_visual_input_ids = {
        str(visual_input.get("input_id"))
        for visual_input in task_record.get("visual_inputs") or []
        if isinstance(visual_input, dict) and visual_input.get("input_id")
    }
    unknown_visual_input_ids = sorted(cited_visual_input_ids - allowed_visual_input_ids)
    if unknown_visual_input_ids:
        errors.append(
            "candidate cites visual input IDs that were not in the task: "
            + ", ".join(unknown_visual_input_ids)
        )
    is_visual_task = task_record.get("primary_method") == "vlm" or "vlm_judgement" in set(
        task_record.get("ai_roles") or []
    )

    if status in FINAL_STATUSES:
        if status not in set(task_record.get("allowed_final_statuses") or []):
            errors.append("final status is not allowed by the execution plan.")
        if not cited_ids:
            errors.append("final AI judgement must cite at least one task evidence_id.")
        if is_visual_task and not cited_visual_input_ids:
            errors.append("final visual AI judgement must cite at least one task visual_input_id.")
        if not task_record.get("final_judgement_allowed"):
            errors.append("final AI judgement is blocked because final_judgement_allowed is false.")
    elif status in BOUNDED_STATUSES:
        if not task_record.get("execution_allowed"):
            errors.append("partial AI observation is blocked because execution_allowed is false.")
        if not cited_ids:
            errors.append("partial AI observation must cite at least one task evidence_id.")
        if is_visual_task and not cited_visual_input_ids:
            errors.append("partial visual AI observation must cite at least one task visual_input_id.")
    elif status in NON_FINDING_STATUSES:
        if cited_ids:
            warnings.append("abstain output cited evidence; citations will be retained only as context.")
    else:
        errors.append("unsupported AI status.")

    reasoning = str(normalized.get("reasoning_summary") or "").strip()
    if status not in NON_FINDING_STATUSES and not reasoning:
        errors.append("non-abstain AI output must include reasoning_summary.")

    return AIValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        normalized=normalized,
    )


def _evidence_locations(task: dict[str, Any], cited_ids: list[str]) -> list[dict[str, Any]]:
    items_by_id = {
        str(item.get("evidence_id")): item
        for item in task.get("evidence_items") or []
        if isinstance(item, dict) and item.get("evidence_id")
    }
    locations: list[dict[str, Any]] = []
    for evidence_id in cited_ids:
        item = items_by_id.get(evidence_id)
        if not item:
            continue
        locations.append(
            {
                "evidence_id": evidence_id,
                "page_url": item.get("page_url"),
                "source_layer": item.get("source_layer"),
                "evidence_type": item.get("evidence_type"),
                "key": item.get("key"),
            }
        )
    return locations


def _visual_input_locations(task: dict[str, Any], cited_visual_input_ids: list[str]) -> list[dict[str, Any]]:
    inputs_by_id = {
        str(item.get("input_id")): item
        for item in task.get("visual_inputs") or []
        if isinstance(item, dict) and item.get("input_id")
    }
    locations: list[dict[str, Any]] = []
    for input_id in cited_visual_input_ids:
        item = inputs_by_id.get(input_id)
        if not item:
            continue
        locations.append(
            {
                "visual_input_id": input_id,
                "page_url": item.get("page_url"),
                "source_layer": "vlm_screenshot_manifest",
                "evidence_type": "vlm_screenshot_input",
                "key": item.get("screenshot_path"),
                "viewport_name": item.get("viewport_name"),
            }
        )
    return locations


def candidate_to_finding(
    candidate: dict[str, Any],
    task: AIAuditTask | dict[str, Any],
) -> dict[str, Any]:
    """Convert a validated model answer into a finding-shaped dictionary."""

    task_record = _task_from_dict(task)
    validation = validate_ai_candidate(candidate, task_record)
    if not validation.valid:
        raise ValueError("AI candidate failed validation: " + "; ".join(validation.errors))
    normalized = validation.normalized
    if normalized["status"] == "abstain":
        raise ValueError("Abstain outputs are audit notes, not findings.")

    raw_id = f"{normalized['task_id']}|{normalized['status']}|{'|'.join(normalized['evidence_ids'])}"
    finding_id = f"ai_fd_{sha256(raw_id.encode('utf-8')).hexdigest()[:16]}"
    cited_evidence = [
        item
        for item in task_record.get("evidence_items") or []
        if item.get("evidence_id") in set(normalized["evidence_ids"])
    ]
    return {
        "finding_id": finding_id,
        "clause_id": task_record["clause_id"],
        "domain": task_record["domain"],
        "title": task_record["title"],
        "status": normalized["status"],
        "severity": task_record["severity"],
        "evidence": normalized.get("reasoning_summary") or "",
        "evidence_items": cited_evidence,
        "evidence_locations": [
            *_evidence_locations(task_record, normalized["evidence_ids"]),
            *_visual_input_locations(task_record, normalized["visual_input_ids"]),
        ],
        "fix": normalized.get("recommended_action") or "",
        "automatable": True,
        "automation_level": "ai_assisted",
        "method": task_record["primary_method"],
        "confidence": float(normalized["confidence"]),
        "reference": task_record["reference"],
        "manual_review_reason": None,
        "metadata": {
            "ai_task_id": task_record["task_id"],
            "ai_roles": task_record.get("ai_roles") or [],
            "visual_input_ids": normalized["visual_input_ids"],
            "ai_validation": validation.to_dict(),
            "model_name": normalized.get("model_name"),
            "limitations": normalized.get("limitations") or task_record.get("limitations") or [],
        },
    }
