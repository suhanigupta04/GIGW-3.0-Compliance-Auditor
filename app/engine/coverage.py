from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from app.engine.executor_registry import build_clause_executor_registry


SCORABLE_STATUSES = {"pass", "fail"}
BOUNDED_STATUSES = {"partial"}


def _group_by_clause(records: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records or []:
        if not isinstance(record, dict):
            continue
        clause_id = str(record.get("clause_id") or "")
        if clause_id:
            grouped[clause_id].append(record)
    return dict(grouped)


def _executor_rows_by_clause() -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for registration in build_clause_executor_registry():
        row = registration.to_dict()
        for clause_id in registration.clause_ids:
            grouped[str(clause_id)].append(row)
    return dict(grouped)


def _executed_layers_by_clause(clause_execution: dict[str, Any] | None) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for layer in (clause_execution or {}).get("executed_layers") or []:
        if not isinstance(layer, dict):
            continue
        layer_name = str(layer.get("layer") or "")
        if not layer_name:
            continue
        for clause_id in layer.get("produced_clause_ids") or []:
            clause_key = str(clause_id)
            if layer_name not in grouped[clause_key]:
                grouped[clause_key].append(layer_name)
    return dict(grouped)


def _ai_execution_counts(ai_execution: dict[str, Any] | None) -> dict[str, Counter[str]]:
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for key, outcome in (
        ("accepted_findings", "accepted"),
        ("abstentions", "abstained"),
        ("rejected_outputs", "rejected"),
        ("skipped_tasks", "skipped"),
    ):
        for item in (ai_execution or {}).get(key) or []:
            if not isinstance(item, dict):
                continue
            clause_id = str(item.get("clause_id") or "")
            if clause_id:
                grouped[clause_id][outcome] += 1
    return dict(grouped)


def _ai_tasks_by_clause(ai_task_plan: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    tasks: dict[str, dict[str, Any]] = {}
    for task in (ai_task_plan or {}).get("tasks") or []:
        if not isinstance(task, dict):
            continue
        clause_id = str(task.get("clause_id") or "")
        if not clause_id:
            continue
        tasks[clause_id] = task
    return tasks


def _decision_state(
    *,
    plan: dict[str, Any],
    accepted: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    executed_layers: list[str],
) -> str:
    accepted_statuses = {str(finding.get("status") or "") for finding in accepted}
    if accepted_statuses & SCORABLE_STATUSES:
        return "scored"
    if accepted_statuses & BOUNDED_STATUSES:
        return "bounded_observation"
    if accepted:
        return "accepted_non_scored"
    if rejected:
        return "engine_rejected"
    if executed_layers:
        return "executed_no_accepted_finding"
    if plan.get("execution_allowed"):
        return "ready_no_finding"
    return str(plan.get("disposition") or "not_executed")


def build_engine_coverage_matrix(
    execution_plan: dict[str, Any] | None,
    *,
    clause_execution: dict[str, Any] | None = None,
    engine_assessment: dict[str, Any] | None = None,
    ai_task_plan: dict[str, Any] | None = None,
    ai_execution: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Join registry, execution plan, AI tasks, findings and score impact per clause."""

    plan_clauses = [
        clause
        for clause in (execution_plan or {}).get("clauses") or []
        if isinstance(clause, dict) and clause.get("clause_id")
    ]
    executors_by_clause = _executor_rows_by_clause()
    executed_layers = _executed_layers_by_clause(clause_execution)
    accepted_by_clause = _group_by_clause((engine_assessment or {}).get("accepted_findings"))
    rejected_by_clause = _group_by_clause((engine_assessment or {}).get("rejected_findings"))
    ai_tasks = _ai_tasks_by_clause(ai_task_plan)
    ai_counts = _ai_execution_counts(ai_execution)

    rows: list[dict[str, Any]] = []
    for plan in plan_clauses:
        clause_id = str(plan["clause_id"])
        executors = executors_by_clause.get(clause_id, [])
        accepted = accepted_by_clause.get(clause_id, [])
        rejected = rejected_by_clause.get(clause_id, [])
        task = ai_tasks.get(clause_id) or {}
        counts = ai_counts.get(clause_id, Counter())
        accepted_statuses = [str(finding.get("status") or "") for finding in accepted]
        rejected_reasons = sorted(
            {
                str(reason)
                for rejected_finding in rejected
                for reason in rejected_finding.get("reasons") or []
            }
        )
        row_decision_state = _decision_state(
            plan=plan,
            accepted=accepted,
            rejected=rejected,
            executed_layers=executed_layers.get(clause_id, []),
        )
        rows.append(
            {
                "clause_id": clause_id,
                "domain": plan.get("domain"),
                "title": plan.get("title"),
                "reference": plan.get("reference"),
                "implementation_status": plan.get("implementation_status"),
                "primary_method": plan.get("primary_method"),
                "disposition": plan.get("disposition"),
                "execution_allowed": bool(plan.get("execution_allowed")),
                "final_judgement_allowed": bool(plan.get("final_judgement_allowed")),
                "confidence_ceiling": plan.get("confidence_ceiling"),
                "evidence_id_count": len(plan.get("evidence_ids") or []),
                "required_evidence_channels": list(plan.get("required_evidence_channels") or []),
                "collected_evidence_channels": list(plan.get("collected_evidence_channels") or []),
                "missing_evidence_channels": list(plan.get("missing_evidence_channels") or []),
                "has_executor": bool(executors),
                "executor_ids": [str(executor.get("executor_id")) for executor in executors],
                "executor_layers": sorted(
                    {
                        str(executor.get("source_layer"))
                        for executor in executors
                        if executor.get("source_layer")
                    }
                ),
                "executed_layers": executed_layers.get(clause_id, []),
                "ai_task_id": task.get("task_id"),
                "ai_roles": list(task.get("ai_roles") or []),
                "ai_ready": bool(task.get("ready_for_ai")),
                "ai_blocked_reasons": list(task.get("blocked_reasons") or []),
                "ai_evidence_id_count": len(task.get("evidence_ids") or []),
                "ai_visual_input_count": len(task.get("visual_inputs") or []),
                "ai_execution_counts": dict(counts),
                "accepted_finding_count": len(accepted),
                "accepted_statuses": accepted_statuses,
                "rejected_finding_count": len(rejected),
                "rejection_reasons": rejected_reasons,
                "score_included": any(status in SCORABLE_STATUSES for status in accepted_statuses),
                "bounded_observation": any(status in BOUNDED_STATUSES for status in accepted_statuses),
                "decision_state": row_decision_state,
            }
        )

    decision_counts = Counter(str(row["decision_state"]) for row in rows)
    disposition_counts = Counter(str(row.get("disposition") or "unknown") for row in rows)
    method_counts = Counter(str(row.get("primary_method") or "unknown") for row in rows)
    implementation_counts = Counter(
        str(row.get("implementation_status") or "unknown") for row in rows
    )
    rows_with_executors = [row for row in rows if row["has_executor"]]
    rows_with_ai_tasks = [row for row in rows if row.get("ai_task_id")]
    return {
        "schema_version": "1.0",
        "clause_count": len(rows),
        "rows": rows,
        "summary": {
            "clause_count": len(rows),
            "executor_mapped_clause_count": len(rows_with_executors),
            "execution_allowed_count": sum(1 for row in rows if row["execution_allowed"]),
            "final_judgement_allowed_count": sum(
                1 for row in rows if row["final_judgement_allowed"]
            ),
            "ai_task_clause_count": len(rows_with_ai_tasks),
            "ai_ready_clause_count": sum(1 for row in rows if row["ai_ready"]),
            "accepted_clause_count": sum(1 for row in rows if row["accepted_finding_count"]),
            "rejected_clause_count": sum(1 for row in rows if row["rejected_finding_count"]),
            "scored_clause_count": sum(1 for row in rows if row["score_included"]),
            "bounded_observation_clause_count": sum(
                1 for row in rows if row["bounded_observation"]
            ),
            "backend_required_count": disposition_counts.get("backend_evidence_required", 0),
            "missing_evidence_count": disposition_counts.get("blocked_missing_evidence", 0),
            "no_executor_clause_count": sum(1 for row in rows if not row["has_executor"]),
            "decision_state_counts": dict(decision_counts),
            "disposition_counts": dict(disposition_counts),
            "primary_method_counts": dict(method_counts),
            "implementation_counts": dict(implementation_counts),
            "coverage_note": (
                "This matrix is the clause-level engine account. It shows what code is "
                "mapped, what evidence was available, what AI task was prepared, what the "
                "engine accepted or rejected, and which clauses entered the tested score."
            ),
        },
    }
