from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.ai.provenance import stable_json_hash


def load_ai_task_plan(path: str | Path) -> dict[str, Any]:
    """Load a persisted ai_task_plan.json artifact."""

    plan_path = Path(path)
    payload = json.loads(plan_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("AI task plan must be a JSON object.")
    if not isinstance(payload.get("tasks"), list):
        raise ValueError("AI task plan must contain a tasks list.")
    return payload


def _selected_task(
    task: dict[str, Any],
    clause_ids: set[str] | None,
    primary_methods: set[str] | None,
    ready_only: bool,
) -> bool:
    if clause_ids and str(task.get("clause_id")) not in clause_ids:
        return False
    if primary_methods and str(task.get("primary_method") or "").lower() not in primary_methods:
        return False
    if ready_only and not bool(task.get("ready_for_ai")):
        return False
    return True


def _seed_candidate(task: dict[str, Any]) -> dict[str, Any]:
    allowed_statuses = [str(status) for status in task.get("allowed_output_statuses") or []]
    status = "abstain" if "abstain" in allowed_statuses else (allowed_statuses[0] if allowed_statuses else "")
    evidence_ids = [] if status == "abstain" else [str(task.get("evidence_ids", [""])[0])]
    candidate = {
        "task_id": task.get("task_id"),
        "clause_id": task.get("clause_id"),
        "status": status,
        "confidence": 0.0,
        "reference": task.get("reference"),
        "evidence_ids": evidence_ids,
        "reasoning_summary": (
            "Seed placeholder. Replace this candidate with a model response or "
            "reviewed expected response before using this case as a benchmark."
        ),
    }
    if task.get("visual_inputs"):
        candidate["visual_input_ids"] = []
    return candidate


def _visual_input_ids(task: dict[str, Any]) -> list[str]:
    return [
        str(visual_input.get("input_id"))
        for visual_input in task.get("visual_inputs") or []
        if isinstance(visual_input, dict) and visual_input.get("input_id")
    ]


def _visual_evidence_ids(task: dict[str, Any]) -> list[str]:
    evidence_ids: list[str] = []
    for visual_input in task.get("visual_inputs") or []:
        if not isinstance(visual_input, dict):
            continue
        evidence_ids.extend(str(evidence_id) for evidence_id in visual_input.get("evidence_ids") or [])
    return list(dict.fromkeys(evidence_ids))


def seed_benchmark_cases_from_task_plan(
    task_plan: dict[str, Any],
    *,
    clause_ids: set[str] | None = None,
    primary_methods: set[str] | None = None,
    ready_only: bool = True,
    limit: int | None = None,
    case_source_type: str = "audit_task_plan_seed",
    source_label: str | None = None,
) -> dict[str, Any]:
    """Create review-ready benchmark case templates from real AI task packets."""

    cases: list[dict[str, Any]] = []
    task_plan_hash = stable_json_hash(task_plan)
    for task in task_plan.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        if not _selected_task(task, clause_ids, primary_methods, ready_only):
            continue
        task_packet_hash = stable_json_hash(task)
        case_id = f"review:{task.get('task_id')}"
        cases.append(
            {
                "case_id": case_id,
                "review_status": "needs_review",
                "source": {
                    "case_source_type": case_source_type,
                    "source_label": source_label,
                    "task_plan_schema_version": task_plan.get("schema_version"),
                    "task_plan_hash": task_plan_hash,
                    "task_packet_hash": task_packet_hash,
                    "task_id": task.get("task_id"),
                    "clause_id": task.get("clause_id"),
                    "reference": task.get("reference"),
                    "catalog_record_hash": task.get("catalog_record_hash"),
                    "ready_for_ai": bool(task.get("ready_for_ai")),
                },
                "review": {
                    "reviewed_by": None,
                    "reviewed_at": None,
                    "review_decision": "pending",
                    "review_note": (
                        "Human review must confirm expected_status, required evidence IDs, "
                        "visual input IDs, confidence bounds and reasoning terms before this "
                        "case is treated as a reviewed benchmark."
                    ),
                },
                "task": task,
                "candidate": _seed_candidate(task),
                "expectation": {
                    "expected_valid": True,
                    "expected_status": "abstain",
                    "required_evidence_ids": [],
                    "required_visual_input_ids": [],
                    "max_confidence": 0.0,
                    "review_note": (
                        "This is a conservative seed expectation. Replace it with "
                        "a reviewed expected outcome before using this case to score a model."
                    ),
                    "review_guidance": {
                        "evidence_ids_to_review": list(task.get("evidence_ids") or []),
                        "visual_input_ids_to_review": _visual_input_ids(task),
                        "visual_evidence_ids_to_review": _visual_evidence_ids(task),
                        "processing_layers": task.get("processing_layers") or {},
                        "judgement_rubric": task.get("judgement_rubric") or {},
                        "note": (
                            "For reviewed non-abstain visual cases, move the cited screenshot "
                            "IDs into required_visual_input_ids and the supporting graph IDs "
                            "into required_evidence_ids."
                        ),
                    },
                },
            }
        )
        if limit is not None and len(cases) >= limit:
            break

    return {
        "schema_version": "1.0",
        "benchmark_type": "ai_candidate_review_seed",
        "case_source_type": case_source_type,
        "source_label": source_label,
        "task_plan_hash": task_plan_hash,
        "review_required": True,
        "case_count": len(cases),
        "cases": cases,
    }
