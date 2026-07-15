from __future__ import annotations

from typing import Any

from app.ai.retrieval import build_task_retrieval_context
from app.ai.response_schema import build_candidate_response_schema
from app.ai.visual_payload import package_visual_inputs
from app.core.config import AppSettings


MODEL_SYSTEM_INSTRUCTION = (
    "You are a GIGW 3.0 compliance audit assistant. You must only judge the "
    "provided official clause using the evidence packet in this request. Do not "
    "use outside knowledge, do not infer facts that are not cited, and do not "
    "rewrite the official guideline wording. If the evidence is insufficient, "
    "return status='abstain'."
)


def build_model_request_payload(
    task: dict[str, Any],
    *,
    settings: AppSettings | None = None,
    include_visual_data: bool = True,
) -> dict[str, Any]:
    """Build the structured payload sent to a local or hosted AI model."""

    allowed_statuses = list(task.get("allowed_output_statuses") or ["abstain"])
    evidence_ids = list(task.get("evidence_ids") or [])
    visual_inputs = package_visual_inputs(
        list(task.get("visual_inputs") or []),
        settings=settings,
        include_data=include_visual_data,
    )
    visual_input_ids = [
        str(visual_input.get("input_id"))
        for visual_input in visual_inputs
        if isinstance(visual_input, dict) and visual_input.get("input_id")
    ]
    retrieval_context = task.get("retrieval_context") or build_task_retrieval_context(task)
    return {
        "schema_version": "1.0",
        "system_instruction": MODEL_SYSTEM_INSTRUCTION,
        "task": {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "domain": task.get("domain"),
            "title": task.get("title"),
            "official_statement": task.get("official_statement"),
            "evaluator_action": task.get("evaluator_action"),
            "reference": task.get("reference"),
            "guideline_version": task.get("guideline_version"),
            "catalog_record_hash": task.get("catalog_record_hash"),
            "official_clause_context": task.get("official_clause_context") or {},
            "automation_context": task.get("automation_context") or {},
            "primary_method": task.get("primary_method"),
            "ai_roles": task.get("ai_roles") or [],
            "processing_layers": task.get("processing_layers") or {},
            "judgement_rubric": task.get("judgement_rubric") or {},
            "limitations": task.get("limitations") or [],
        },
        "judgement_policy": {
            "allowed_output_statuses": allowed_statuses,
            "allowed_final_statuses": list(task.get("allowed_final_statuses") or []),
            "final_judgement_allowed": bool(task.get("final_judgement_allowed")),
            "execution_allowed": bool(task.get("execution_allowed")),
            "confidence_ceiling": float(task.get("confidence_ceiling") or 0.0),
            "abstention_required_when": [
                "The answer would require evidence outside this request.",
                "The evidence does not directly support one of the allowed statuses.",
                "The task is visual but screenshots/visual inputs are missing or insufficient.",
                "The task asks for backend/internal proof not present in the evidence packet.",
            ],
        },
        "evidence_packet": {
            "evidence_ids": evidence_ids,
            "evidence_items": list(task.get("evidence_items") or []),
            "visual_input_ids": visual_input_ids,
            "visual_inputs": visual_inputs,
            "citation_rule": (
                "For every non-abstain output, evidence_ids must be a non-empty "
                "subset of evidence_packet.evidence_ids. Do not cite page URLs, "
                "screenshots, or observations that are absent from this packet."
            ),
            "visual_citation_rule": (
                "For every non-abstain visual/VLM output, visual_input_ids must be a non-empty "
                "subset of evidence_packet.visual_input_ids. Do not cite screenshots that are absent "
                "from this packet."
            ),
        },
        "retrieval_context": retrieval_context,
        "required_response_json": {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": f"one of: {', '.join(allowed_statuses)}",
            "confidence": (
                "number between 0 and "
                f"{float(task.get('confidence_ceiling') or 0.0):.3f}"
            ),
            "reference": task.get("reference"),
            "evidence_ids": "list of cited evidence IDs from evidence_packet.evidence_ids",
            "visual_input_ids": (
                "for visual/VLM tasks, list of cited screenshot input IDs from "
                "evidence_packet.visual_input_ids"
            ),
            "reasoning_summary": (
                "brief explanation grounded only in cited evidence; do not include "
                "hidden chain-of-thought"
            ),
            "recommended_action": "optional concise fix or next evidence request",
            "limitations": "optional list of remaining limitations",
        },
        "required_response_schema": build_candidate_response_schema(task),
        "validation_reminder": (
            "The auditor will reject the response if the task ID, clause ID, "
            "official reference, status, confidence, or cited evidence IDs do not "
            "match this request."
        ),
    }
