from __future__ import annotations

from typing import Any


def build_candidate_response_schema(task: dict[str, Any]) -> dict[str, Any]:
    """Build the task-specific JSON Schema expected from a model adapter."""

    allowed_statuses = list(task.get("allowed_output_statuses") or ["abstain"])
    evidence_ids = list(task.get("evidence_ids") or [])
    visual_input_ids = [
        str(visual_input.get("input_id"))
        for visual_input in task.get("visual_inputs") or []
        if isinstance(visual_input, dict) and visual_input.get("input_id")
    ]
    confidence_ceiling = float(task.get("confidence_ceiling") or 0.0)
    is_visual_task = task.get("primary_method") == "vlm" or "vlm_judgement" in set(task.get("ai_roles") or [])
    required_fields = [
        "task_id",
        "clause_id",
        "status",
        "confidence",
        "reference",
        "evidence_ids",
        "reasoning_summary",
    ]
    if is_visual_task:
        required_fields.append("visual_input_ids")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "GIGW AI Candidate Judgement",
        "type": "object",
        "additionalProperties": True,
        "required": required_fields,
        "properties": {
            "task_id": {"const": task.get("task_id")},
            "clause_id": {"const": task.get("clause_id")},
            "status": {"enum": allowed_statuses},
            "confidence": {
                "type": "number",
                "minimum": 0,
                "maximum": confidence_ceiling,
            },
            "reference": {"const": task.get("reference")},
            "evidence_ids": {
                "type": "array",
                "items": {"enum": evidence_ids} if evidence_ids else {"type": "string"},
                "uniqueItems": True,
            },
            "visual_input_ids": {
                "type": "array",
                "items": {"enum": visual_input_ids} if visual_input_ids else {"type": "string"},
                "uniqueItems": True,
                "description": "Screenshot input IDs cited by a visual/VLM judgement.",
            },
            "reasoning_summary": {
                "type": "string",
                "minLength": 1,
                "description": (
                    "Concise evidence-grounded explanation. Do not include hidden chain-of-thought."
                ),
            },
            "recommended_action": {"type": "string"},
            "limitations": {
                "type": "array",
                "items": {"type": "string"},
            },
            "model_name": {"type": "string"},
        },
        "allOf": [
            {
                "if": {"properties": {"status": {"const": "abstain"}}},
                "then": {"properties": {"evidence_ids": {"maxItems": len(evidence_ids)}}},
                "else": {"properties": {"evidence_ids": {"minItems": 1}}},
            },
            *(
                [
                    {
                        "if": {"properties": {"status": {"const": "abstain"}}},
                        "then": {"properties": {"visual_input_ids": {"maxItems": len(visual_input_ids)}}},
                        "else": {"properties": {"visual_input_ids": {"minItems": 1}}},
                    }
                ]
                if is_visual_task
                else []
            ),
        ],
    }


def validate_candidate_against_response_schema(
    candidate: dict[str, Any],
    schema: dict[str, Any],
) -> list[str]:
    """Small local validator for the generated schema subset we use.

    The project avoids relying on optional jsonschema at runtime. This function
    validates the important schema constraints that directly prevent unsafe model
    output from entering the audit engine.
    """

    errors: list[str] = []
    required = schema.get("required") or []
    for field_name in required:
        if field_name not in candidate:
            errors.append(f"{field_name} is required by the AI response schema.")

    properties = schema.get("properties") or {}
    for field_name in ("task_id", "clause_id", "reference"):
        expected = (properties.get(field_name) or {}).get("const")
        if field_name in candidate and candidate.get(field_name) != expected:
            errors.append(f"{field_name} must match the task schema.")

    status = candidate.get("status")
    allowed_statuses = (properties.get("status") or {}).get("enum") or []
    if status not in allowed_statuses:
        errors.append("status is not allowed by the AI response schema.")

    confidence = candidate.get("confidence")
    confidence_schema = properties.get("confidence") or {}
    if not isinstance(confidence, int | float) or isinstance(confidence, bool):
        errors.append("confidence must be numeric in the AI response schema.")
    else:
        minimum = float(confidence_schema.get("minimum", 0))
        maximum = float(confidence_schema.get("maximum", 0))
        if float(confidence) < minimum or float(confidence) > maximum:
            errors.append("confidence is outside the AI response schema range.")

    evidence_ids = candidate.get("evidence_ids")
    if not isinstance(evidence_ids, list):
        errors.append("evidence_ids must be a list in the AI response schema.")
        evidence_ids = []
    if len(evidence_ids) != len(set(str(evidence_id) for evidence_id in evidence_ids)):
        errors.append("evidence_ids must be unique in the AI response schema.")
    allowed_evidence_ids = set(
        ((properties.get("evidence_ids") or {}).get("items") or {}).get("enum") or []
    )
    if allowed_evidence_ids:
        unknown = sorted(str(evidence_id) for evidence_id in evidence_ids if evidence_id not in allowed_evidence_ids)
        if unknown:
            errors.append("evidence_ids contains values outside the AI response schema: " + ", ".join(unknown))
    if status != "abstain" and not evidence_ids:
        errors.append("non-abstain AI response must cite at least one evidence_id.")

    visual_input_ids = candidate.get("visual_input_ids") or []
    if not isinstance(visual_input_ids, list):
        errors.append("visual_input_ids must be a list in the AI response schema.")
        visual_input_ids = []
    if len(visual_input_ids) != len(set(str(input_id) for input_id in visual_input_ids)):
        errors.append("visual_input_ids must be unique in the AI response schema.")
    allowed_visual_input_ids = set(
        ((properties.get("visual_input_ids") or {}).get("items") or {}).get("enum") or []
    )
    if allowed_visual_input_ids:
        unknown_visual_ids = sorted(
            str(input_id) for input_id in visual_input_ids if input_id not in allowed_visual_input_ids
        )
        if unknown_visual_ids:
            errors.append(
                "visual_input_ids contains values outside the AI response schema: "
                + ", ".join(unknown_visual_ids)
            )
    visual_required = any(
        (condition.get("else") or {}).get("properties", {}).get("visual_input_ids", {}).get("minItems") == 1
        for condition in schema.get("allOf") or []
    )
    if visual_required and status != "abstain" and not visual_input_ids:
        errors.append("non-abstain visual AI response must cite at least one visual_input_id.")

    reasoning = candidate.get("reasoning_summary")
    if not isinstance(reasoning, str) or not reasoning.strip():
        errors.append("reasoning_summary must be a non-empty string in the AI response schema.")

    return errors
