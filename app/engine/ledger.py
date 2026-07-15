from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


SCORABLE_STATUSES = {"pass", "fail"}
FINAL_STATUSES = {"pass", "fail", "not_applicable"}
BOUNDED_STATUSES = {"partial"}


def _records_by_clause(records: list[dict[str, Any]] | None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records or []:
        if not isinstance(record, dict):
            continue
        clause_id = str(record.get("clause_id") or "")
        if clause_id:
            grouped[clause_id].append(record)
    return dict(grouped)


def _produced_layers(clause_execution: dict[str, Any] | None) -> dict[str, list[str]]:
    layers_by_clause: dict[str, list[str]] = defaultdict(list)
    for layer in (clause_execution or {}).get("executed_layers") or []:
        if not isinstance(layer, dict):
            continue
        layer_name = str(layer.get("layer") or "unknown")
        for clause_id in layer.get("produced_clause_ids") or []:
            clause_key = str(clause_id)
            if layer_name not in layers_by_clause[clause_key]:
                layers_by_clause[clause_key].append(layer_name)
    return dict(layers_by_clause)


def _ai_task_rows(ai_task_plan: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for task in (ai_task_plan or {}).get("tasks") or []:
        if not isinstance(task, dict):
            continue
        clause_id = str(task.get("clause_id") or "")
        if not clause_id:
            continue
        rows[clause_id] = {
            "ready_for_ai": bool(task.get("ready_for_ai")),
            "blocked_reasons": list(task.get("blocked_reasons") or []),
            "evidence_id_count": len(task.get("evidence_ids") or []),
            "visual_input_count": len(task.get("visual_inputs") or []),
            "allowed_output_statuses": list(task.get("allowed_output_statuses") or []),
        }
    return rows


def _ai_execution_counts(ai_execution: dict[str, Any] | None) -> dict[str, Counter]:
    counters: dict[str, Counter] = defaultdict(Counter)
    for key, label in (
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
                counters[clause_id][label] += 1
    return dict(counters)


def _decision_state(
    *,
    plan: dict[str, Any],
    accepted: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    produced_layers: list[str],
) -> str:
    accepted_statuses = {str(finding.get("status") or "") for finding in accepted}
    if accepted_statuses & SCORABLE_STATUSES:
        return "scored"
    if accepted_statuses & FINAL_STATUSES:
        return "final_not_scored"
    if accepted_statuses & BOUNDED_STATUSES:
        return "bounded_observation"
    if rejected:
        return "engine_rejected"
    if produced_layers:
        return "produced_no_accepted_judgement"
    if plan.get("execution_allowed"):
        return "ready_no_finding"
    return str(plan.get("disposition") or "blocked")


def build_audit_engine_ledger(
    execution_plan: dict[str, Any] | None,
    clause_execution: dict[str, Any] | None,
    engine_assessment: dict[str, Any] | None,
    ai_task_plan: dict[str, Any] | None = None,
    ai_execution: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a plain clause-by-clause account of what the audit engine did.

    This artifact is intentionally factual. It does not create new compliance
    decisions; it explains how candidate findings moved through the execution
    plan, deterministic executors, AI task layer, and final engine gate.
    """

    plan_clauses = [
        clause
        for clause in (execution_plan or {}).get("clauses") or []
        if isinstance(clause, dict) and clause.get("clause_id")
    ]
    accepted_by_clause = _records_by_clause((engine_assessment or {}).get("accepted_findings"))
    rejected_by_clause = _records_by_clause((engine_assessment or {}).get("rejected_findings"))
    layers_by_clause = _produced_layers(clause_execution)
    ai_tasks_by_clause = _ai_task_rows(ai_task_plan)
    ai_counts_by_clause = _ai_execution_counts(ai_execution)

    rows: list[dict[str, Any]] = []
    for plan in plan_clauses:
        clause_id = str(plan["clause_id"])
        accepted = accepted_by_clause.get(clause_id, [])
        rejected = rejected_by_clause.get(clause_id, [])
        produced = layers_by_clause.get(clause_id, [])
        accepted_statuses = [str(finding.get("status") or "") for finding in accepted]
        rejected_reasons = sorted(
            {
                str(reason)
                for rejected_finding in rejected
                for reason in (rejected_finding.get("reasons") or [])
            }
        )
        ai_task = ai_tasks_by_clause.get(clause_id, {})
        ai_counts = ai_counts_by_clause.get(clause_id, Counter())
        rows.append(
            {
                "clause_id": clause_id,
                "domain": plan.get("domain"),
                "title": plan.get("title"),
                "reference": plan.get("reference"),
                "implementation_status": plan.get("implementation_status"),
                "primary_method": plan.get("primary_method"),
                "execution_allowed": bool(plan.get("execution_allowed")),
                "final_judgement_allowed": bool(plan.get("final_judgement_allowed")),
                "allowed_final_statuses": list(plan.get("allowed_final_statuses") or []),
                "disposition": plan.get("disposition"),
                "execution_reason": plan.get("execution_reason"),
                "required_evidence_channels": list(plan.get("required_evidence_channels") or []),
                "collected_evidence_channels": list(plan.get("collected_evidence_channels") or []),
                "missing_evidence_channels": list(plan.get("missing_evidence_channels") or []),
                "evidence_id_count": len(plan.get("evidence_ids") or []),
                "confidence_ceiling": plan.get("confidence_ceiling"),
                "deterministic_layers": produced,
                "accepted_finding_count": len(accepted),
                "accepted_statuses": accepted_statuses,
                "rejected_finding_count": len(rejected),
                "rejection_reasons": rejected_reasons,
                "scored": any(status in SCORABLE_STATUSES for status in accepted_statuses),
                "ai_ready": bool(ai_task.get("ready_for_ai", False)),
                "ai_blocked_reasons": list(ai_task.get("blocked_reasons") or []),
                "ai_task_evidence_id_count": int(ai_task.get("evidence_id_count") or 0),
                "ai_visual_input_count": int(ai_task.get("visual_input_count") or 0),
                "ai_accepted_count": int(ai_counts.get("accepted", 0)),
                "ai_abstention_count": int(ai_counts.get("abstained", 0)),
                "ai_rejected_output_count": int(ai_counts.get("rejected", 0)),
                "ai_skipped_task_count": int(ai_counts.get("skipped", 0)),
                "decision_state": _decision_state(
                    plan=plan,
                    accepted=accepted,
                    rejected=rejected,
                    produced_layers=produced,
                ),
            }
        )

    decision_counts = Counter(row["decision_state"] for row in rows)
    disposition_counts = Counter(str(row.get("disposition") or "unknown") for row in rows)
    implemented_rows = [
        row
        for row in rows
        if row.get("implementation_status") in {"implemented", "partially_implemented"}
    ]
    return {
        "schema_version": "1.0",
        "clause_count": len(rows),
        "rows": rows,
        "summary": {
            "scored_clause_count": sum(1 for row in rows if row["scored"]),
            "accepted_clause_count": sum(1 for row in rows if row["accepted_finding_count"] > 0),
            "rejected_clause_count": sum(1 for row in rows if row["rejected_finding_count"] > 0),
            "execution_allowed_count": sum(1 for row in rows if row["execution_allowed"]),
            "implemented_clause_count": len(implemented_rows),
            "ai_ready_clause_count": sum(1 for row in rows if row["ai_ready"]),
            "decision_state_counts": dict(decision_counts),
            "disposition_counts": dict(disposition_counts),
            "ledger_note": (
                "This ledger explains engine processing for each official clause. "
                "Only rows with scored=true contribute to the tested compliance score."
            ),
        },
    }
