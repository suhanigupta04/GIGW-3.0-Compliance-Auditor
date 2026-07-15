from __future__ import annotations

from collections import Counter
from hashlib import sha256
from typing import Any

from app.ai.contracts import AIAuditTask, AITaskPlan
from app.ai.retrieval import build_task_retrieval_context
from app.ai.visual_rubrics import visual_judgement_rubric_for_clause
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


AI_METHODS = {"nlp", "vlm", "llm", "rag", "browser_automation", "accessibility_engine"}
AI_ROLES_WITH_JUDGEMENT = {
    "nlp_judgement",
    "vlm_judgement",
    "browser_judgement",
    "accessibility_mapping",
    "document_judgement",
    "confidence_scoring",
}
JUDGEMENT_ROLE_BY_METHOD = {
    "nlp": "nlp_judgement",
    "vlm": "vlm_judgement",
    "browser_automation": "browser_judgement",
    "accessibility_engine": "accessibility_mapping",
    "backend_audit": "document_judgement",
}
MAX_EVIDENCE_VALUE_CHARS = 1200
MAX_EVIDENCE_ITEMS_PER_TASK = 60


def _stable_task_id(clause_id: str, evidence_ids: list[str]) -> str:
    raw = f"{clause_id}|{'|'.join(evidence_ids)}"
    return f"ai_task_{sha256(raw.encode('utf-8')).hexdigest()[:16]}"


def _compact_value(value: Any, limit: int = MAX_EVIDENCE_VALUE_CHARS) -> Any:
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, list):
        return [_compact_value(item, limit=300) for item in value[:20]]
    if isinstance(value, dict):
        compact: dict[str, Any] = {}
        for key, item in list(value.items())[:30]:
            compact[str(key)] = _compact_value(item, limit=300)
        return compact
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3]}..."


def _compact_evidence_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "evidence_id": item.get("evidence_id"),
        "evidence_type": item.get("evidence_type"),
        "source_layer": item.get("source_layer"),
        "page_url": item.get("page_url"),
        "key": item.get("key"),
        "summary": _compact_value(item.get("summary"), limit=500),
        "value": _compact_value(item.get("value")),
        "confidence": item.get("confidence"),
        "evidence_quality": item.get("evidence_quality"),
        "collected_at": item.get("collected_at"),
    }


def _matrix_entries_by_clause(matrix: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("clause_id")): entry
        for entry in matrix.get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _evidence_items_by_id(evidence_graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("evidence_id")): item
        for item in evidence_graph.get("evidence_items") or []
        if isinstance(item, dict) and item.get("evidence_id")
    }


def _visual_inputs_for_clause(audit_result: dict[str, Any], clause_id: str) -> list[dict[str, Any]]:
    manifest = audit_result.get("vlm_screenshot_manifest") or {}
    inputs: list[dict[str, Any]] = []
    for screenshot in manifest.get("screenshot_inputs") or []:
        if not isinstance(screenshot, dict):
            continue
        target_ids = {
            str(target.get("clause_id"))
            for target in screenshot.get("visual_clause_targets") or []
            if isinstance(target, dict) and target.get("clause_id")
        }
        if clause_id not in target_ids:
            continue
        inputs.append(
            {
                "input_id": screenshot.get("input_id"),
                "page_url": screenshot.get("page_url"),
                "screenshot_path": screenshot.get("screenshot_path"),
                "viewport_name": screenshot.get("viewport_name"),
                "viewport": screenshot.get("viewport"),
                "page_types": screenshot.get("page_types") or [],
                "status": screenshot.get("status"),
            }
        )
    return inputs


def _visual_evidence_ids_by_input(
    visual_inputs: list[dict[str, Any]],
    evidence_by_id: dict[str, dict[str, Any]],
) -> dict[str, list[str]]:
    """Map VLM manifest screenshot inputs back to evidence graph IDs."""

    screenshot_items = [
        item
        for item in evidence_by_id.values()
        if item.get("evidence_type") in {"screenshot", "responsive_snapshot"}
    ]
    mapped: dict[str, list[str]] = {}
    for visual_input in visual_inputs:
        input_id = str(visual_input.get("input_id") or "")
        screenshot_path = str(visual_input.get("screenshot_path") or "")
        page_url = str(visual_input.get("page_url") or "")
        if not input_id or not screenshot_path:
            continue
        evidence_ids: list[str] = []
        for item in screenshot_items:
            item_path = str(item.get("value") or "")
            item_page_url = str(item.get("page_url") or "")
            if item_path != screenshot_path:
                continue
            if page_url and item_page_url and item_page_url != page_url:
                continue
            evidence_id = item.get("evidence_id")
            if evidence_id:
                evidence_ids.append(str(evidence_id))
        mapped[input_id] = list(dict.fromkeys(evidence_ids))
    return mapped


def _has_real_judgement_role(ai_roles: list[str]) -> bool:
    return bool(AI_ROLES_WITH_JUDGEMENT.intersection(ai_roles))


def _allowed_output_statuses(plan_clause: dict[str, Any]) -> list[str]:
    statuses: list[str] = ["abstain"]
    if plan_clause.get("execution_allowed"):
        statuses.append("partial")
    for status in plan_clause.get("allowed_final_statuses") or []:
        if status not in statuses:
            statuses.append(str(status))
    return statuses


def _official_clause_context(clause: Any) -> dict[str, Any]:
    return {
        "clause_id": clause.clause_id,
        "domain": clause.domain.value,
        "guideline_number": clause.guideline_number,
        "title": clause.title,
        "statement": clause.statement,
        "benefit": clause.benefit,
        "government_action": clause.government_action,
        "developer_action": clause.developer_action,
        "evaluator_action": clause.evaluator_action,
        "gigw_reference": clause.gigw_reference,
        "wcag_reference": clause.wcag_reference,
        "guideline_version": clause.guideline_version,
        "source_url": clause.source_url,
        "source_section": clause.source_section,
        "source_line_start": clause.source_line_start,
        "source_line_end": clause.source_line_end,
        "source_text_hash": clause.source_text_hash,
        "catalog_record_hash": clause.catalog_record_hash,
    }


def _automation_context(matrix_entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "implementation_status": matrix_entry.get("implementation_status"),
        "public_testability": matrix_entry.get("public_testability"),
        "best_possible_automation": matrix_entry.get("best_possible_automation"),
        "primary_method": matrix_entry.get("primary_method"),
        "supporting_tools": list(matrix_entry.get("supporting_tools") or []),
        "ai_roles": list(matrix_entry.get("ai_roles") or []),
        "required_evidence": list(matrix_entry.get("required_evidence") or []),
        "evidence_channels": list(matrix_entry.get("evidence_channels") or []),
        "automation_strategy": matrix_entry.get("automation_strategy"),
        "human_review_policy": matrix_entry.get("human_review_policy"),
        "page_level_mapping": matrix_entry.get("page_level_mapping"),
        "false_positive_risks": list(matrix_entry.get("false_positive_risks") or []),
        "notes": matrix_entry.get("notes"),
    }


def _judgement_layer(primary_method: str, ai_roles: list[str]) -> dict[str, Any]:
    role = JUDGEMENT_ROLE_BY_METHOD.get(primary_method)
    if role and role in ai_roles:
        return {
            "layer": primary_method,
            "role": role,
            "enabled": True,
            "purpose": "Evaluate task-provided evidence for the official clause within the allowed status policy.",
        }
    if primary_method in {"nlp", "vlm", "browser_automation", "accessibility_engine", "backend_audit"}:
        return {
            "layer": primary_method,
            "role": role,
            "enabled": False,
            "purpose": "Primary method is recorded, but no matching judgement role is enabled for this task.",
        }
    return {
        "layer": primary_method or "unknown",
        "role": None,
        "enabled": False,
        "purpose": "No task-specific judgement layer is enabled.",
    }


def _processing_layers(
    *,
    primary_method: str,
    ai_roles: list[str],
    retrieval_context: dict[str, Any],
) -> dict[str, Any]:
    retrieval_primary = retrieval_context.get("primary_clause") or {}
    retrieval_enabled = retrieval_primary.get("clause_id") is not None
    return {
        "retrieval_grounding": {
            "layer": "rag",
            "role": "rag_mapping" if "rag_mapping" in ai_roles else None,
            "enabled": retrieval_enabled,
            "primary_clause_id": retrieval_primary.get("clause_id"),
            "purpose": "Retrieve and verify official local GIGW clause context before judgement.",
        },
        "judgement": _judgement_layer(primary_method, ai_roles),
        "confidence": {
            "layer": "confidence",
            "role": "confidence_scoring" if "confidence_scoring" in ai_roles else None,
            "enabled": "confidence_scoring" in ai_roles,
            "purpose": "Apply the task confidence ceiling; it is not a separate compliance judgement.",
        },
        "fix_generation": {
            "layer": "fix_generation",
            "role": "llm_fix_generation" if "llm_fix_generation" in ai_roles else None,
            "enabled": "llm_fix_generation" in ai_roles,
            "purpose": "Generate remediation text only after evidence-bound judgement is accepted.",
        },
    }


def _judgement_rubric(clause_id: str, primary_method: str) -> dict[str, Any]:
    if primary_method == "vlm":
        return visual_judgement_rubric_for_clause(clause_id)
    return {
        "rubric_id": f"{primary_method or 'unknown'}_bounded_judgement_v1",
        "judgement_layer": primary_method or "unknown",
        "clause_scope": "Bounded judgement using only task-provided evidence and official clause context.",
        "must_inspect": [
            "Use the official clause statement and evaluator action supplied in this task.",
            "Use only evidence IDs supplied in this task packet.",
        ],
        "must_not_claim": [
            "Do not issue final compliance status unless the task explicitly allows it.",
            "Do not cite facts or evidence outside the task packet.",
        ],
        "non_abstain_requirements": [
            "Cite at least one evidence_id from the task.",
            "Respect the task confidence ceiling and allowed output statuses.",
        ],
    }


def build_ai_audit_tasks(
    audit_result: dict[str, Any],
    execution_plan: dict[str, Any],
    evidence_graph: dict[str, Any],
    matrix: dict[str, Any] | None = None,
    *,
    include_blocked: bool = True,
) -> AITaskPlan:
    """Create evidence packets that a model may use for clause judgement.

    This function does not call a model and does not make compliance decisions.
    It defines exactly what evidence, statuses, references, and confidence range
    a future model adapter is allowed to use.
    """

    matrix = matrix or load_automation_matrix()
    matrix_by_clause = _matrix_entries_by_clause(matrix)
    evidence_by_id = _evidence_items_by_id(evidence_graph)
    catalog = get_clause_catalog()
    tasks: list[AIAuditTask] = []

    for plan_clause in execution_plan.get("clauses") or []:
        if not isinstance(plan_clause, dict):
            continue
        clause_id = str(plan_clause.get("clause_id") or "")
        matrix_entry = matrix_by_clause.get(clause_id, {})
        ai_roles = [
            str(role)
            for role in matrix_entry.get("ai_roles") or []
            if role and str(role) != "none"
        ]
        primary_method = str(plan_clause.get("primary_method") or matrix_entry.get("primary_method") or "")
        if primary_method not in AI_METHODS and not ai_roles:
            continue
        if not _has_real_judgement_role(ai_roles):
            continue

        evidence_ids = [
            str(evidence_id)
            for evidence_id in plan_clause.get("evidence_ids") or []
            if str(evidence_id) in evidence_by_id
        ]
        visual_inputs = _visual_inputs_for_clause(audit_result, clause_id)
        visual_evidence_by_input = _visual_evidence_ids_by_input(visual_inputs, evidence_by_id)
        enriched_visual_inputs: list[dict[str, Any]] = []
        visual_evidence_ids: list[str] = []
        for visual_input in visual_inputs:
            enriched = dict(visual_input)
            input_evidence_ids = visual_evidence_by_input.get(str(visual_input.get("input_id") or ""), [])
            if input_evidence_ids:
                enriched["evidence_ids"] = input_evidence_ids
                visual_evidence_ids.extend(input_evidence_ids)
            enriched_visual_inputs.append(enriched)
        evidence_ids = list(dict.fromkeys([*evidence_ids, *visual_evidence_ids]))
        compact_items = [
            _compact_evidence_item(evidence_by_id[evidence_id])
            for evidence_id in evidence_ids[:MAX_EVIDENCE_ITEMS_PER_TASK]
        ]
        clause = catalog.require(clause_id)
        task_seed = {
            "task_id": _stable_task_id(clause_id, evidence_ids),
            "clause_id": clause_id,
            "title": str(plan_clause.get("title") or clause.title),
            "official_statement": str(plan_clause.get("official_statement") or clause.statement),
            "evaluator_action": str(plan_clause.get("evaluator_action") or clause.evaluator_action),
            "reference": str(plan_clause.get("reference") or clause.gigw_reference),
            "catalog_record_hash": plan_clause.get("catalog_record_hash") or clause.catalog_record_hash,
            "official_clause_context": _official_clause_context(clause),
            "automation_context": _automation_context(matrix_entry),
            "evidence_items": compact_items,
        }
        retrieval_context = build_task_retrieval_context(task_seed, matrix=matrix)
        retrieval_primary = retrieval_context.get("primary_clause") or {}
        has_generated_rag_context = retrieval_primary.get("clause_id") == clause_id
        blocked_reasons: list[str] = []
        if not plan_clause.get("execution_allowed"):
            blocked_reasons.append(str(plan_clause.get("disposition") or "execution_not_allowed"))
        if not evidence_ids:
            blocked_reasons.append("no_clause_linked_evidence")
        if primary_method == "vlm" and not enriched_visual_inputs:
            blocked_reasons.append("missing_vlm_screenshot_input")
        missing_channels = [
            str(channel)
            for channel in plan_clause.get("missing_evidence_channels") or []
            if not (channel == "rag_clause_context" and has_generated_rag_context)
        ]
        if missing_channels:
            blocked_reasons.append(
                "missing_evidence_channels:" + ",".join(missing_channels)
            )

        ready_for_ai = not blocked_reasons
        if not include_blocked and not ready_for_ai:
            continue
        allowed_output_statuses = _allowed_output_statuses(plan_clause)
        task_id = str(task_seed["task_id"])
        processing_layers = _processing_layers(
            primary_method=primary_method,
            ai_roles=ai_roles,
            retrieval_context=retrieval_context,
        )
        tasks.append(
            AIAuditTask(
                task_id=task_id,
                clause_id=clause_id,
                domain=str(plan_clause.get("domain") or clause.domain.value),
                title=task_seed["title"],
                official_statement=task_seed["official_statement"],
                evaluator_action=task_seed["evaluator_action"],
                reference=task_seed["reference"],
                guideline_version=str(plan_clause.get("guideline_version") or clause.guideline_version),
                catalog_record_hash=task_seed["catalog_record_hash"],
                official_clause_context=task_seed["official_clause_context"],
                automation_context=task_seed["automation_context"],
                retrieval_context=retrieval_context,
                severity=clause.severity.value,
                primary_method=primary_method,
                ai_roles=ai_roles,
                processing_layers=processing_layers,
                judgement_rubric=_judgement_rubric(clause_id, primary_method),
                evidence_ids=evidence_ids,
                evidence_items=compact_items,
                visual_inputs=enriched_visual_inputs,
                execution_allowed=bool(plan_clause.get("execution_allowed")),
                final_judgement_allowed=bool(plan_clause.get("final_judgement_allowed")),
                allowed_final_statuses=[
                    str(status) for status in plan_clause.get("allowed_final_statuses") or []
                ],
                allowed_output_statuses=allowed_output_statuses,
                confidence_ceiling=float(plan_clause.get("confidence_ceiling") or 0.0),
                ready_for_ai=ready_for_ai,
                blocked_reasons=list(dict.fromkeys(blocked_reasons)),
                limitations=list(plan_clause.get("limitations") or []),
            )
        )

    method_counts = Counter(task.primary_method for task in tasks)
    role_counts = Counter(role for task in tasks for role in task.ai_roles)
    judgement_layer_counts = Counter(
        str(task.processing_layers.get("judgement", {}).get("layer") or "unknown")
        for task in tasks
        if task.processing_layers.get("judgement", {}).get("enabled")
    )
    retrieval_grounded_task_count = sum(
        1
        for task in tasks
        if task.processing_layers.get("retrieval_grounding", {}).get("enabled")
    )
    ready_count = sum(1 for task in tasks if task.ready_for_ai)
    return AITaskPlan(
        schema_version="1.0",
        task_count=len(tasks),
        ready_task_count=ready_count,
        blocked_task_count=len(tasks) - ready_count,
        tasks=tasks,
        summary={
            "method_counts": dict(method_counts),
            "ai_role_counts": dict(role_counts),
            "judgement_layer_counts": dict(judgement_layer_counts),
            "evidence_bound_task_count": sum(1 for task in tasks if task.evidence_ids),
            "visual_task_count": sum(1 for task in tasks if task.primary_method == "vlm"),
            "retrieval_grounded_task_count": retrieval_grounded_task_count,
            "nlp_judgement_task_count": judgement_layer_counts.get("nlp", 0),
            "vlm_judgement_task_count": judgement_layer_counts.get("vlm", 0),
            "browser_judgement_task_count": judgement_layer_counts.get("browser_automation", 0),
            "accessibility_mapping_task_count": judgement_layer_counts.get("accessibility_engine", 0),
            "confidence_scoring_requested_count": sum(
                1
                for task in tasks
                if task.processing_layers.get("confidence", {}).get("enabled")
            ),
            "fix_generation_requested_count": sum(
                1
                for task in tasks
                if task.processing_layers.get("fix_generation", {}).get("enabled")
            ),
            "task_policy": (
                "AI tasks are evidence packets. Retrieval grounding, judgement, "
                "confidence, and fix generation are separate layers. A model output "
                "must pass validation before it can become a finding."
            ),
        },
    )
