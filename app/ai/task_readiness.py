from __future__ import annotations

from collections import Counter
from typing import Any


def _task_judgement_layer(task: dict[str, Any]) -> str:
    judgement = ((task.get("processing_layers") or {}).get("judgement") or {})
    return str(judgement.get("layer") or task.get("primary_method") or "unknown")


def _task_has_retrieval_grounding(task: dict[str, Any]) -> bool:
    retrieval = ((task.get("processing_layers") or {}).get("retrieval_grounding") or {})
    return bool(retrieval.get("enabled"))


def _task_has_confidence_layer(task: dict[str, Any]) -> bool:
    confidence = ((task.get("processing_layers") or {}).get("confidence") or {})
    return bool(confidence.get("enabled"))


def _task_has_fix_generation(task: dict[str, Any]) -> bool:
    fix_generation = ((task.get("processing_layers") or {}).get("fix_generation") or {})
    return bool(fix_generation.get("enabled"))


def _row_readiness_state(task: dict[str, Any]) -> str:
    if task.get("ready_for_ai"):
        return "ready"
    blocked_reasons = [str(reason) for reason in task.get("blocked_reasons") or []]
    if any(reason == "no_clause_linked_evidence" for reason in blocked_reasons):
        return "blocked_missing_clause_evidence"
    if any(reason == "missing_vlm_screenshot_input" for reason in blocked_reasons):
        return "blocked_missing_visual_input"
    if any(reason.startswith("missing_evidence_channels:") for reason in blocked_reasons):
        return "blocked_missing_required_channel"
    if blocked_reasons:
        return "blocked_by_execution_policy"
    return "blocked_unknown"


def build_ai_task_readiness_matrix(ai_task_plan: dict[str, Any] | None) -> dict[str, Any]:
    """Build a clause-wise account of AI task readiness without executing a model."""

    tasks = [
        task
        for task in (ai_task_plan or {}).get("tasks") or []
        if isinstance(task, dict) and task.get("clause_id")
    ]
    rows: list[dict[str, Any]] = []
    for task in tasks:
        blocked_reasons = [str(reason) for reason in task.get("blocked_reasons") or []]
        evidence_items = [
            item
            for item in task.get("evidence_items") or []
            if isinstance(item, dict)
        ]
        visual_inputs = [
            item
            for item in task.get("visual_inputs") or []
            if isinstance(item, dict)
        ]
        evidence_types = sorted(
            {
                str(item.get("evidence_type"))
                for item in evidence_items
                if item.get("evidence_type")
            }
        )
        source_layers = sorted(
            {
                str(item.get("source_layer"))
                for item in evidence_items
                if item.get("source_layer")
            }
        )
        retrieval_context = task.get("retrieval_context") or {}
        primary_clause = retrieval_context.get("primary_clause") or {}
        rows.append(
            {
                "task_id": task.get("task_id"),
                "clause_id": str(task.get("clause_id")),
                "domain": task.get("domain"),
                "title": task.get("title"),
                "primary_method": task.get("primary_method"),
                "judgement_layer": _task_judgement_layer(task),
                "ai_roles": list(task.get("ai_roles") or []),
                "ready_for_ai": bool(task.get("ready_for_ai")),
                "readiness_state": _row_readiness_state(task),
                "blocked_reasons": blocked_reasons,
                "execution_allowed": bool(task.get("execution_allowed")),
                "final_judgement_allowed": bool(task.get("final_judgement_allowed")),
                "allowed_output_statuses": list(task.get("allowed_output_statuses") or []),
                "confidence_ceiling": task.get("confidence_ceiling"),
                "evidence_id_count": len(task.get("evidence_ids") or []),
                "evidence_item_count": len(evidence_items),
                "evidence_types": evidence_types,
                "source_layers": source_layers,
                "visual_input_count": len(visual_inputs),
                "visual_input_ids": [
                    str(item.get("input_id"))
                    for item in visual_inputs
                    if item.get("input_id")
                ],
                "retrieval_grounded": _task_has_retrieval_grounding(task),
                "retrieved_primary_clause_id": primary_clause.get("clause_id"),
                "retrieved_primary_reference": primary_clause.get("gigw_reference"),
                "confidence_layer_requested": _task_has_confidence_layer(task),
                "fix_generation_requested": _task_has_fix_generation(task),
                "limitations": list(task.get("limitations") or []),
            }
        )

    readiness_counts = Counter(row["readiness_state"] for row in rows)
    method_counts = Counter(str(row.get("primary_method") or "unknown") for row in rows)
    judgement_counts = Counter(str(row.get("judgement_layer") or "unknown") for row in rows)
    role_counts = Counter(role for row in rows for role in row.get("ai_roles") or [])
    blocked_reason_counts = Counter(
        reason
        for row in rows
        for reason in row.get("blocked_reasons") or []
    )
    return {
        "schema_version": "1.0",
        "task_count": len(rows),
        "rows": rows,
        "summary": {
            "task_count": len(rows),
            "ready_task_count": sum(1 for row in rows if row["ready_for_ai"]),
            "blocked_task_count": sum(1 for row in rows if not row["ready_for_ai"]),
            "evidence_bound_task_count": sum(
                1 for row in rows if row["evidence_id_count"] > 0
            ),
            "visual_task_count": sum(
                1 for row in rows if str(row.get("primary_method")) == "vlm"
            ),
            "visual_input_ready_task_count": sum(
                1 for row in rows if row["visual_input_count"] > 0
            ),
            "retrieval_grounded_task_count": sum(
                1 for row in rows if row["retrieval_grounded"]
            ),
            "confidence_layer_requested_count": sum(
                1 for row in rows if row["confidence_layer_requested"]
            ),
            "fix_generation_requested_count": sum(
                1 for row in rows if row["fix_generation_requested"]
            ),
            "readiness_state_counts": dict(readiness_counts),
            "primary_method_counts": dict(method_counts),
            "judgement_layer_counts": dict(judgement_counts),
            "ai_role_counts": dict(role_counts),
            "blocked_reason_counts": dict(blocked_reason_counts),
            "readiness_note": (
                "This matrix explains AI task readiness only. A ready task still cannot "
                "affect scoring unless model output validation, benchmark readiness, the "
                "AI scoring gate, and the final audit engine gate all pass."
            ),
        },
    }
