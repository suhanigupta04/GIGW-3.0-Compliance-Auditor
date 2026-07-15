from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from time import monotonic
from typing import Any, Callable

from app.ai.adapters import AIAdapter, AbstainingAIAdapter
from app.ai.provenance import build_ai_task_provenance, build_candidate_provenance
from app.ai.validator import candidate_to_finding, validate_ai_candidate


@dataclass(frozen=True)
class AIExecutionConfig:
    execute_blocked_tasks: bool = False
    max_tasks: int | None = None
    max_total_seconds: float | None = 300.0


def _adapter_id(adapter: AIAdapter) -> str:
    return str(getattr(adapter, "adapter_id", adapter.__class__.__name__))


def _task_layer(task: dict[str, Any]) -> str:
    judgement = ((task.get("processing_layers") or {}).get("judgement") or {})
    return str(judgement.get("layer") or task.get("primary_method") or "unknown")


def _task_roles(task: dict[str, Any]) -> list[str]:
    return [str(role) for role in task.get("ai_roles") or []]


def _benchmark_blocked_reasons(
    task: dict[str, Any],
    benchmark_readiness: dict[str, Any] | None,
) -> list[str]:
    layers = (benchmark_readiness or {}).get("layers") or {}
    if not isinstance(layers, dict) or not layers:
        return []

    roles_to_require: list[str] = []
    retrieval = ((task.get("processing_layers") or {}).get("retrieval_grounding") or {})
    if retrieval.get("enabled") and "rag_mapping" in layers:
        roles_to_require.append("rag_mapping")
    judgement = ((task.get("processing_layers") or {}).get("judgement") or {})
    judgement_role = judgement.get("role")
    if judgement_role and str(judgement_role) in layers:
        roles_to_require.append(str(judgement_role))

    blocked: list[str] = []
    for role in dict.fromkeys(roles_to_require):
        layer_readiness = layers.get(role) or {}
        if layer_readiness.get("ready_for_scoring") is True:
            continue
        violations = [
            str(violation)
            for violation in layer_readiness.get("violations") or []
            if violation
        ]
        reason = f"benchmark_layer_not_ready:{role}"
        if violations:
            reason += ":" + " | ".join(violations[:3])
        blocked.append(reason)
    return blocked


def _manifest_record(
    task: dict[str, Any],
    *,
    outcome: str,
    reasons: list[str] | None = None,
    warnings: list[str] | None = None,
    status: str | None = None,
    confidence: float | None = None,
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    evidence_ids = [str(evidence_id) for evidence_id in task.get("evidence_ids") or []]
    visual_inputs = [
        visual_input
        for visual_input in task.get("visual_inputs") or []
        if isinstance(visual_input, dict)
    ]
    return {
        "task_id": task.get("task_id"),
        "clause_id": task.get("clause_id"),
        "domain": task.get("domain"),
        "primary_method": task.get("primary_method"),
        "judgement_layer": _task_layer(task),
        "ai_roles": _task_roles(task),
        "outcome": outcome,
        "status": status,
        "confidence": confidence,
        "ready_for_ai": bool(task.get("ready_for_ai")),
        "execution_allowed": bool(task.get("execution_allowed")),
        "final_judgement_allowed": bool(task.get("final_judgement_allowed")),
        "allowed_output_statuses": list(task.get("allowed_output_statuses") or []),
        "evidence_id_count": len(evidence_ids),
        "visual_input_count": len(visual_inputs),
        "blocked_reasons": list(task.get("blocked_reasons") or []),
        "reasons": reasons or [],
        "warnings": warnings or [],
        "provenance": provenance or {},
    }


def _execution_manifest(task_records: list[dict[str, Any]]) -> dict[str, Any]:
    outcome_counts = Counter(str(record.get("outcome") or "unknown") for record in task_records)
    layer_counts = Counter(str(record.get("judgement_layer") or "unknown") for record in task_records)
    role_counts = Counter(
        str(role)
        for record in task_records
        for role in record.get("ai_roles") or []
    )
    accepted_task_ids = [
        str(record.get("task_id"))
        for record in task_records
        if record.get("outcome") == "accepted"
    ]
    blocked_or_rejected_task_ids = [
        str(record.get("task_id"))
        for record in task_records
        if record.get("outcome") in {"skipped", "rejected", "adapter_error"}
    ]
    return {
        "schema_version": "1.0",
        "task_count": len(task_records),
        "outcome_counts": dict(outcome_counts),
        "judgement_layer_counts": dict(layer_counts),
        "ai_role_counts": dict(role_counts),
        "accepted_task_ids": accepted_task_ids,
        "blocked_or_rejected_task_ids": blocked_or_rejected_task_ids,
        "records": task_records,
        "manifest_note": (
            "This manifest is the audit trail for AI processing. It records one outcome "
            "per task before any model output can become an accepted finding."
        ),
    }


def run_ai_task_plan(
    ai_task_plan: dict[str, Any],
    adapter: AIAdapter | None = None,
    config: AIExecutionConfig | None = None,
    should_cancel: Callable[[], bool] | None = None,
    benchmark_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute evidence-bound AI tasks through a fail-closed validation gate."""

    adapter = adapter or AbstainingAIAdapter()
    config = config or AIExecutionConfig()
    tasks = [
        task
        for task in ai_task_plan.get("tasks") or []
        if isinstance(task, dict)
    ]
    if config.max_tasks is not None:
        tasks = tasks[: max(config.max_tasks, 0)]

    started_at = monotonic()
    stopped_reason: str | None = None
    accepted_findings: list[dict[str, Any]] = []
    abstentions: list[dict[str, Any]] = []
    rejected_outputs: list[dict[str, Any]] = []
    skipped_tasks: list[dict[str, Any]] = []
    task_records: list[dict[str, Any]] = []

    for task in tasks:
        if should_cancel and should_cancel():
            stopped_reason = "cancel_requested"
            break
        if (
            config.max_total_seconds is not None
            and monotonic() - started_at > config.max_total_seconds
        ):
            stopped_reason = "time_budget_exceeded"
            break
        task_provenance = build_ai_task_provenance(task)
        if not task.get("ready_for_ai") and not config.execute_blocked_tasks:
            reasons = task.get("blocked_reasons") or ["task_not_ready_for_ai"]
            skipped_tasks.append(
                {
                    "task_id": task.get("task_id"),
                    "clause_id": task.get("clause_id"),
                    "reasons": reasons,
                    "provenance": task_provenance,
                }
            )
            task_records.append(
                _manifest_record(
                    task,
                    outcome="skipped",
                    reasons=list(reasons),
                    provenance=task_provenance,
                )
            )
            continue
        benchmark_blocked_reasons = _benchmark_blocked_reasons(task, benchmark_readiness)
        if benchmark_blocked_reasons:
            skipped_tasks.append(
                {
                    "task_id": task.get("task_id"),
                    "clause_id": task.get("clause_id"),
                    "reasons": benchmark_blocked_reasons,
                    "provenance": task_provenance,
                }
            )
            task_records.append(
                _manifest_record(
                    task,
                    outcome="skipped",
                    reasons=benchmark_blocked_reasons,
                    warnings=["benchmark_readiness_gate"],
                    provenance=task_provenance,
                )
            )
            continue
        try:
            candidate = adapter.generate(task)
        except Exception as error:  # pragma: no cover - exact adapter failures vary.
            reasons = ["adapter_error"]
            error_type = error.__class__.__name__
            error_message = str(error)
            rejected_outputs.append(
                {
                    "task_id": task.get("task_id"),
                    "clause_id": task.get("clause_id"),
                    "reasons": reasons,
                    "error": error_message,
                    "error_type": error_type,
                    "adapter_id": _adapter_id(adapter),
                    "provenance": task_provenance,
                }
            )
            task_records.append(
                _manifest_record(
                    task,
                    outcome="adapter_error",
                    reasons=reasons,
                    warnings=[
                        f"adapter_id={_adapter_id(adapter)}",
                        f"error_type={error_type}",
                    ],
                    provenance=task_provenance,
                )
            )
            continue

        validation = validate_ai_candidate(candidate, task)
        candidate_provenance = build_candidate_provenance(candidate)
        validation_hash = build_candidate_provenance(validation.to_dict())["candidate_hash"]
        provenance = {
            **task_provenance,
            **candidate_provenance,
            "validation_hash": validation_hash,
        }
        if not validation.valid:
            rejected_outputs.append(
                {
                    "task_id": task.get("task_id"),
                    "clause_id": task.get("clause_id"),
                    "reasons": validation.errors,
                    "warnings": validation.warnings,
                    "candidate": validation.normalized,
                    "provenance": provenance,
                }
            )
            task_records.append(
                _manifest_record(
                    task,
                    outcome="rejected",
                    reasons=validation.errors,
                    warnings=validation.warnings,
                    status=validation.normalized.get("status"),
                    confidence=validation.normalized.get("confidence"),
                    provenance=provenance,
                )
            )
            continue
        if validation.normalized["status"] == "abstain":
            abstentions.append(
                {
                    "task_id": task.get("task_id"),
                    "clause_id": task.get("clause_id"),
                    "reasons": [validation.normalized.get("reasoning_summary") or "abstained"],
                    "warnings": validation.warnings,
                    "candidate": validation.normalized,
                    "provenance": provenance,
                }
            )
            task_records.append(
                _manifest_record(
                    task,
                    outcome="abstained",
                    reasons=[validation.normalized.get("reasoning_summary") or "abstained"],
                    warnings=validation.warnings,
                    status=validation.normalized.get("status"),
                    confidence=validation.normalized.get("confidence"),
                    provenance=provenance,
                )
            )
            continue
        finding = candidate_to_finding(validation.normalized, task)
        finding.setdefault("metadata", {})["ai_provenance"] = {
            **provenance,
        }
        accepted_findings.append(finding)
        task_records.append(
            _manifest_record(
                task,
                outcome="accepted",
                warnings=validation.warnings,
                status=validation.normalized.get("status"),
                confidence=validation.normalized.get("confidence"),
                provenance=provenance,
            )
        )
    attempted_task_count = len(task_records)
    remaining_task_count = max(len(tasks) - attempted_task_count, 0)

    accepted_status_counts = Counter(
        str(finding.get("status") or "unknown") for finding in accepted_findings
    )
    manifest = _execution_manifest(task_records)
    return {
        "schema_version": "1.0",
        "adapter_id": _adapter_id(adapter),
        "input_task_count": len(tasks),
        "attempted_task_count": attempted_task_count,
        "remaining_task_count": remaining_task_count,
        "stopped_reason": stopped_reason,
        "accepted_findings": accepted_findings,
        "abstentions": abstentions,
        "rejected_outputs": rejected_outputs,
        "skipped_tasks": skipped_tasks,
        "execution_manifest": manifest,
        "summary": {
            "accepted_finding_count": len(accepted_findings),
            "abstention_count": len(abstentions),
            "rejected_output_count": len(rejected_outputs),
            "skipped_task_count": len(skipped_tasks),
            "attempted_task_count": attempted_task_count,
            "remaining_task_count": remaining_task_count,
            "stopped_reason": stopped_reason,
            "max_total_seconds": config.max_total_seconds,
            "benchmark_blocked_task_count": sum(
                1
                for record in task_records
                if any(
                    str(reason).startswith("benchmark_layer_not_ready:")
                    for reason in record.get("reasons") or []
                )
            ),
            "accepted_status_counts": dict(accepted_status_counts),
            "task_outcome_counts": manifest["outcome_counts"],
            "judgement_layer_counts": manifest["judgement_layer_counts"],
            "ai_role_counts": manifest["ai_role_counts"],
            "provenance_note": (
                "Each AI task execution records request, response-schema, evidence-packet, "
                "retrieval-context, candidate, and validation hashes for audit reproducibility."
            ),
            "execution_note": (
                "AI outputs are fail-closed. Only validated, evidence-cited, "
                "execution-plan-compatible outputs become findings."
            ),
        },
    }
