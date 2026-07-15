from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from app.engine.executor_registry import build_clause_executor_registry
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


FINAL_STATUSES = {"pass", "fail", "not_applicable"}
SCORABLE_STATUSES = {"pass", "fail"}
BOUNDED_STATUSES = {"partial"}


def _group_records_by_clause(records: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records or []:
        if not isinstance(record, dict):
            continue
        clause_id = str(record.get("clause_id") or "")
        if clause_id:
            grouped[clause_id].append(record)
    return dict(grouped)


def _matrix_by_clause(matrix: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    matrix = matrix or load_automation_matrix()
    return {
        str(entry.get("clause_id")): entry
        for entry in matrix.get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _plan_by_clause(execution_plan: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {
        str(clause.get("clause_id")): clause
        for clause in (execution_plan or {}).get("clauses") or []
        if isinstance(clause, dict) and clause.get("clause_id")
    }


def _evidence_links_by_clause(evidence_graph: dict[str, Any] | None) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for link in (evidence_graph or {}).get("clause_evidence_links") or []:
        if not isinstance(link, dict):
            continue
        clause_id = str(link.get("clause_id") or "")
        if not clause_id:
            continue
        grouped[clause_id].extend(str(item) for item in link.get("evidence_ids") or [])
    return {
        clause_id: list(dict.fromkeys(evidence_ids))
        for clause_id, evidence_ids in grouped.items()
    }


def _executor_ids_by_clause() -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for registration in build_clause_executor_registry():
        for clause_id in registration.clause_ids:
            grouped[str(clause_id)].append(registration.executor_id)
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


def _ai_tasks_by_clause(ai_task_plan: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    tasks: dict[str, dict[str, Any]] = {}
    for task in (ai_task_plan or {}).get("tasks") or []:
        if not isinstance(task, dict):
            continue
        clause_id = str(task.get("clause_id") or "")
        if clause_id:
            tasks[clause_id] = task
    return tasks


def _ai_counts_by_clause(ai_execution: dict[str, Any] | None) -> dict[str, Counter[str]]:
    grouped: dict[str, Counter[str]] = defaultdict(Counter)
    for key, state in (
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
                grouped[clause_id][state] += 1
    return dict(grouped)


def _mapping_status(
    *,
    accepted: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    plan: dict[str, Any],
    executed_layers: list[str],
) -> str:
    accepted_statuses = {str(finding.get("status") or "") for finding in accepted}
    if accepted_statuses & SCORABLE_STATUSES:
        return "scored_final"
    if accepted_statuses & FINAL_STATUSES:
        return "final_not_scored"
    if accepted_statuses & BOUNDED_STATUSES:
        return "bounded_observation"
    if accepted:
        return "accepted_non_judgement"
    if rejected:
        return "integrity_rejected"
    if executed_layers:
        return "executor_ran_no_accepted_output"
    if plan.get("execution_allowed"):
        return "ready_no_output"
    return str(plan.get("disposition") or "not_mapped")


def _unknown_clause_ids(*record_groups: dict[str, Any], official_ids: set[str]) -> list[str]:
    unknown: set[str] = set()
    for group in record_groups:
        unknown.update(str(clause_id) for clause_id in group if clause_id not in official_ids)
    return sorted(unknown)


def build_official_clause_mapping(
    execution_plan: dict[str, Any] | None,
    *,
    evidence_graph: dict[str, Any] | None = None,
    clause_execution: dict[str, Any] | None = None,
    engine_assessment: dict[str, Any] | None = None,
    ai_task_plan: dict[str, Any] | None = None,
    ai_execution: dict[str, Any] | None = None,
    matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the authoritative per-clause mapping used by the audit engine.

    This artifact does not create new compliance results. It joins the official
    catalog, automation matrix, execution plan, evidence graph, deterministic
    executors, AI tasks and engine decision gate so every GIGW clause is
    explicitly accounted for.
    """

    catalog = get_clause_catalog()
    official_clauses = catalog.all()
    official_ids = {clause.clause_id for clause in official_clauses}
    matrix_rows = _matrix_by_clause(matrix)
    plan_rows = _plan_by_clause(execution_plan)
    evidence_ids_by_clause = _evidence_links_by_clause(evidence_graph)
    executor_ids = _executor_ids_by_clause()
    executed_layers = _executed_layers_by_clause(clause_execution)
    accepted = _group_records_by_clause((engine_assessment or {}).get("accepted_findings"))
    rejected = _group_records_by_clause((engine_assessment or {}).get("rejected_findings"))
    ai_tasks = _ai_tasks_by_clause(ai_task_plan)
    ai_counts = _ai_counts_by_clause(ai_execution)

    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []

    missing_matrix_ids = sorted(official_ids - set(matrix_rows))
    missing_plan_ids = sorted(official_ids - set(plan_rows))
    if missing_matrix_ids:
        errors.append("Automation matrix missing official clauses: " + ", ".join(missing_matrix_ids))
    if missing_plan_ids:
        errors.append("Execution plan missing official clauses: " + ", ".join(missing_plan_ids))

    unknown_ids = _unknown_clause_ids(
        matrix_rows,
        plan_rows,
        evidence_ids_by_clause,
        executor_ids,
        executed_layers,
        accepted,
        rejected,
        ai_tasks,
        ai_counts,
        official_ids=official_ids,
    )
    if unknown_ids:
        errors.append("Non-official clause ids found in engine mapping inputs: " + ", ".join(unknown_ids))

    for clause in official_clauses:
        clause_id = clause.clause_id
        matrix_entry = matrix_rows.get(clause_id, {})
        plan = plan_rows.get(clause_id, {})
        accepted_findings = accepted.get(clause_id, [])
        rejected_findings = rejected.get(clause_id, [])
        accepted_statuses = [str(finding.get("status") or "") for finding in accepted_findings]
        rejected_reasons = sorted(
            {
                str(reason)
                for rejected_finding in rejected_findings
                for reason in rejected_finding.get("reasons") or []
            }
        )
        task = ai_tasks.get(clause_id, {})
        counts = ai_counts.get(clause_id, Counter())
        clause_executed_layers = executed_layers.get(clause_id, [])
        mapping_status = _mapping_status(
            accepted=accepted_findings,
            rejected=rejected_findings,
            plan=plan,
            executed_layers=clause_executed_layers,
        )
        if plan and matrix_entry and plan.get("implementation_status") != matrix_entry.get("implementation_status"):
            warnings.append(f"{clause_id}: execution plan implementation_status differs from automation matrix.")
        if plan and matrix_entry and plan.get("primary_method") != matrix_entry.get("primary_method"):
            warnings.append(f"{clause_id}: execution plan primary_method differs from automation matrix.")
        rows.append(
            {
                "clause_id": clause_id,
                "domain": clause.domain.value,
                "guideline_number": clause.guideline_number,
                "title": clause.title,
                "official_statement": clause.statement,
                "reference": clause.gigw_reference,
                "catalog_record_hash": clause.catalog_record_hash,
                "matrix_implementation_status": matrix_entry.get("implementation_status"),
                "matrix_primary_method": matrix_entry.get("primary_method"),
                "matrix_ai_roles": list(matrix_entry.get("ai_roles") or []),
                "plan_disposition": plan.get("disposition"),
                "execution_allowed": bool(plan.get("execution_allowed")),
                "final_judgement_allowed": bool(plan.get("final_judgement_allowed")),
                "allowed_final_statuses": list(plan.get("allowed_final_statuses") or []),
                "required_evidence_channels": list(plan.get("required_evidence_channels") or []),
                "collected_evidence_channels": list(plan.get("collected_evidence_channels") or []),
                "missing_evidence_channels": list(plan.get("missing_evidence_channels") or []),
                "evidence_ids": evidence_ids_by_clause.get(clause_id, list(plan.get("evidence_ids") or [])),
                "executor_ids": executor_ids.get(clause_id, []),
                "executed_layers": clause_executed_layers,
                "accepted_finding_count": len(accepted_findings),
                "accepted_statuses": accepted_statuses,
                "rejected_finding_count": len(rejected_findings),
                "rejection_reasons": rejected_reasons,
                "ai_task_id": task.get("task_id"),
                "ai_ready": bool(task.get("ready_for_ai")),
                "ai_roles": list(task.get("ai_roles") or []),
                "ai_allowed_output_statuses": list(task.get("allowed_output_statuses") or []),
                "ai_execution_counts": dict(counts),
                "score_included": any(status in SCORABLE_STATUSES for status in accepted_statuses),
                "mapping_status": mapping_status,
            }
        )

    status_counts = Counter(row["mapping_status"] for row in rows)
    method_counts = Counter(str(row.get("matrix_primary_method") or "unknown") for row in rows)
    implementation_counts = Counter(str(row.get("matrix_implementation_status") or "unknown") for row in rows)
    return {
        "schema_version": "1.0",
        "official_clause_count": len(official_clauses),
        "mapped_clause_count": len(rows),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "rows": rows,
        "summary": {
            "official_clause_count": len(official_clauses),
            "mapped_clause_count": len(rows),
            "mapped_all_official_clauses": len(rows) == len(official_clauses) and not missing_plan_ids and not missing_matrix_ids,
            "scored_clause_count": sum(1 for row in rows if row["score_included"]),
            "accepted_clause_count": sum(1 for row in rows if row["accepted_finding_count"]),
            "rejected_clause_count": sum(1 for row in rows if row["rejected_finding_count"]),
            "executor_mapped_clause_count": sum(1 for row in rows if row["executor_ids"]),
            "executed_layer_clause_count": sum(1 for row in rows if row["executed_layers"]),
            "ai_task_clause_count": sum(1 for row in rows if row.get("ai_task_id")),
            "ai_ready_clause_count": sum(1 for row in rows if row["ai_ready"]),
            "mapping_status_counts": dict(status_counts),
            "primary_method_counts": dict(method_counts),
            "implementation_counts": dict(implementation_counts),
            "error_count": len(errors),
            "warning_count": len(warnings),
            "mapping_note": (
                "This is the authoritative 88-clause audit-engine mapping. Every row starts "
                "from the official GIGW catalog and shows the exact matrix method, executor, "
                "evidence, AI task and decision-gate state for that clause."
            ),
        },
    }
