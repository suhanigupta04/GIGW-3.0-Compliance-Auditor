from __future__ import annotations

from collections import Counter
from typing import Any, Callable

from app.ai.adapters import AIAdapter
from app.ai.benchmark_readiness import build_runtime_ai_layer_status
from app.ai.deployment import build_ai_model_deployment_status
from app.ai.grounding import build_ai_audit_tasks
from app.ai.runner import AIExecutionConfig, run_ai_task_plan
from app.ai.review import build_ai_review_observations
from app.ai.scoring_gate import (
    gate_ai_findings_for_scoring,
    merge_ai_findings_for_engine,
    validate_ai_scoring_gate,
)
from app.ai.task_readiness import build_ai_task_readiness_matrix
from app.core.scoring import score_finding_records
from app.engine.audit_engine import build_engine_assessment
from app.engine.clause_mapping import build_official_clause_mapping
from app.engine.coverage import build_engine_coverage_matrix
from app.engine.decision_validator import validate_findings_against_execution_plan
from app.engine.executor import _browser_evidence_with_scope, run_current_clause_executors
from app.engine.ledger import build_audit_engine_ledger
from app.engine.official_summary import build_official_88_clause_audit_summary
from app.engine.plan_finalization import finalize_findings_from_execution_plan
from app.engine.planner import build_audit_execution_plan
from app.engine.validator import validate_execution_plan
from app.evidence.completeness import assess_evidence_completeness
from app.evidence.graph import build_evidence_graph


def _count_statuses(findings: list[dict[str, Any]]) -> dict[str, int]:
    return dict(Counter(str(finding.get("status") or "unknown") for finding in findings))


def _apply_execution_plan_confidence_ceilings(
    findings: list[dict[str, Any]],
    execution_plan: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    plans_by_clause = {
        str(plan.get("clause_id")): plan
        for plan in execution_plan.get("clauses") or []
        if isinstance(plan, dict) and plan.get("clause_id")
    }
    adjusted: list[dict[str, Any]] = []
    adjustment_records: list[dict[str, Any]] = []
    for finding in findings:
        if not isinstance(finding, dict):
            adjusted.append(finding)
            continue
        plan = plans_by_clause.get(str(finding.get("clause_id") or ""))
        confidence = finding.get("confidence")
        ceiling = (plan or {}).get("confidence_ceiling")
        if (
            isinstance(confidence, int | float)
            and not isinstance(confidence, bool)
            and isinstance(ceiling, int | float)
            and not isinstance(ceiling, bool)
            and float(confidence) > float(ceiling)
        ):
            capped = dict(finding)
            capped["confidence"] = float(ceiling)
            metadata = dict(capped.get("metadata") or {})
            metadata["original_confidence_before_plan_ceiling"] = float(confidence)
            metadata["execution_plan_confidence_ceiling"] = float(ceiling)
            capped["metadata"] = metadata
            adjusted.append(capped)
            adjustment_records.append(
                {
                    "clause_id": capped.get("clause_id"),
                    "original_confidence": float(confidence),
                    "capped_confidence": float(ceiling),
                }
            )
            continue
        adjusted.append(finding)
    return adjusted, {
        "adjusted_finding_count": len(adjustment_records),
        "adjustments": adjustment_records,
    }


def _build_engine_trace(outputs: dict[str, Any]) -> dict[str, Any]:
    clause_execution = outputs.get("clause_execution") or {}
    evidence_graph = outputs.get("evidence_graph") or {}
    execution_plan = outputs.get("execution_plan") or {}
    ai_task_plan = outputs.get("ai_task_plan") or {}
    ai_execution = outputs.get("ai_execution") or {}
    engine_assessment = outputs.get("engine_assessment") or {}
    score = outputs.get("score") or {}

    stages = [
        {
            "stage": "deterministic_clause_execution",
            "status": "completed",
            "finding_count": clause_execution.get("final_finding_count", 0),
            "executed_layers": [
                layer.get("layer")
                for layer in clause_execution.get("executed_layers") or []
                if isinstance(layer, dict)
            ],
            "skipped_layers": [
                layer.get("layer")
                for layer in clause_execution.get("skipped_layers") or []
                if isinstance(layer, dict)
            ],
        },
        {
            "stage": "evidence_graph",
            "status": "completed",
            "evidence_count": len(evidence_graph.get("evidence_items") or []),
            "clause_link_count": len(evidence_graph.get("clause_evidence_links") or []),
        },
        {
            "stage": "execution_planning",
            "status": "completed",
            "clause_count": execution_plan.get("clause_count", 0),
            "execution_allowed_count": (execution_plan.get("summary") or {}).get(
                "execution_allowed_count",
                0,
            ),
        },
        {
            "stage": "ai_task_preparation",
            "status": "completed",
            "task_count": ai_task_plan.get("task_count", len(ai_task_plan.get("tasks") or [])),
            "ready_task_count": (ai_task_plan.get("summary") or {}).get("ready_task_count", 0),
        },
        {
            "stage": "ai_execution",
            "status": "completed",
            "accepted_ai_finding_count": len(ai_execution.get("accepted_findings") or []),
            "abstention_count": len(ai_execution.get("abstentions") or []),
            "skipped_task_count": len(ai_execution.get("skipped_tasks") or []),
            "rejected_output_count": len(ai_execution.get("rejected_outputs") or []),
        },
        {
            "stage": "engine_decision_gate",
            "status": "completed",
            "accepted_finding_count": len(engine_assessment.get("accepted_findings") or []),
            "rejected_finding_count": len(engine_assessment.get("rejected_findings") or []),
            "valid": bool(engine_assessment.get("valid")),
        },
        {
            "stage": "scoring",
            "status": "completed",
            "scored_checks": score.get("scored_checks", 0),
            "tested_compliance_score": score.get("tested_compliance_score"),
            "final_gigw_score_publishable": bool(score.get("final_gigw_score_publishable")),
        },
    ]
    return {
        "schema_version": "1.0",
        "stage_count": len(stages),
        "stages": stages,
        "candidate_finding_status_counts": _count_statuses(outputs.get("findings") or []),
        "accepted_finding_status_counts": _count_statuses(
            engine_assessment.get("accepted_findings") or []
        ),
        "engine_note": (
            "This trace records the single processing path used after crawling. "
            "Scores are calculated only after evidence mapping, execution planning, "
            "AI gating, and the final engine decision gate have completed."
        ),
    }


def run_processing_engine(
    audit_result: dict[str, Any],
    *,
    seed_findings: list[dict[str, Any]] | None = None,
    audit_mode: str | None = None,
    ai_adapter: AIAdapter | None = None,
    benchmark_readiness: dict[str, Any] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    ai_execution_config: AIExecutionConfig | None = None,
) -> dict[str, Any]:
    """Run the post-crawl audit engine through one accountable path."""

    scoped_browser_evidence = _browser_evidence_with_scope(
        audit_result.get("browser_evidence"),
        audit_result,
    )
    if scoped_browser_evidence is not audit_result.get("browser_evidence"):
        audit_result = {**audit_result, "browser_evidence": scoped_browser_evidence}

    outputs: dict[str, Any] = {}

    findings, clause_execution = run_current_clause_executors(
        audit_result,
        seed_findings=seed_findings if seed_findings is not None else audit_result.get("findings", []),
        audit_mode=audit_mode or str(audit_result.get("audit_mode") or ""),
    )
    outputs["findings"] = findings
    outputs["clause_execution"] = clause_execution

    evidence_graph = build_evidence_graph(
        audit_result.get("crawl"),
        findings,
        audit_result.get("rendered_evidence"),
        audit_result.get("accessibility_analysis"),
        audit_result.get("document_evidence_plan"),
        document_fetch=audit_result.get("document_fetch"),
        link_check=audit_result.get("link_check"),
        browser_evidence=audit_result.get("browser_evidence"),
        artifact_manifest=audit_result.get("artifact_manifest"),
        security_evidence=audit_result.get("security_evidence"),
        rendered_pages=audit_result.get("rendered_pages"),
        accessibility_analyses=audit_result.get("accessibility_analyses"),
        external_accessibility_analyses=audit_result.get("external_accessibility_analyses"),
        rendered_link_discovery=audit_result.get("rendered_link_discovery"),
        rendered_route_crawl=audit_result.get("rendered_route_crawl"),
        language_target_crawl=audit_result.get("language_target_crawl"),
        soft_404_evidence=audit_result.get("soft_404_evidence"),
        site_signals=audit_result.get("site_signals"),
        multilingual_pair_manifest=audit_result.get("multilingual_pair_manifest"),
        audit_url=audit_result.get("url"),
    )
    outputs["evidence_graph"] = evidence_graph

    outputs["evidence_completeness"] = assess_evidence_completeness(
        audit_result,
        evidence_graph,
    ).to_dict()
    outputs["execution_plan"] = build_audit_execution_plan(
        audit_result,
        evidence_graph,
    ).to_dict()
    outputs["execution_plan_validation"] = validate_execution_plan(
        outputs["execution_plan"],
        evidence_graph,
    ).to_dict()
    outputs["findings"], outputs["plan_finalization"] = finalize_findings_from_execution_plan(
        outputs["findings"],
        outputs["execution_plan"],
    )
    outputs["clause_execution"]["final_finding_count"] = len(outputs["findings"])
    outputs["clause_execution"].setdefault("executed_layers", []).append(
        {
            "layer": "execution_plan_finalization",
            "input": "execution_plan",
            "produced_finding_count": outputs["plan_finalization"]["generated_final_finding_count"],
            "produced_clause_ids": outputs["plan_finalization"]["generated_clause_ids"],
        }
    )
    outputs["ai_task_plan"] = build_ai_audit_tasks(
        audit_result,
        outputs["execution_plan"],
        evidence_graph,
    ).to_dict()
    outputs["ai_task_readiness"] = build_ai_task_readiness_matrix(outputs["ai_task_plan"])
    outputs["ai_execution"] = run_ai_task_plan(
        outputs["ai_task_plan"],
        adapter=ai_adapter,
        config=ai_execution_config,
        should_cancel=should_cancel,
        benchmark_readiness=benchmark_readiness,
    )
    outputs["benchmark_ai_layer_readiness"] = benchmark_readiness
    outputs["ai_layer_readiness"] = build_runtime_ai_layer_status(
        outputs["ai_task_plan"],
        outputs["ai_execution"],
        benchmark_readiness=benchmark_readiness,
    )
    outputs["ai_model_deployment"] = build_ai_model_deployment_status(
        benchmark_readiness=benchmark_readiness,
    )
    outputs["ai_scoring_gate"] = gate_ai_findings_for_scoring(
        outputs["ai_execution"],
        outputs["ai_layer_readiness"],
    )
    outputs["ai_scoring_gate_validation"] = validate_ai_scoring_gate(
        outputs["ai_execution"],
        outputs["ai_layer_readiness"],
        outputs["ai_scoring_gate"],
    ).to_dict()
    outputs["ai_review_observations"] = build_ai_review_observations(
        outputs["ai_execution"],
        outputs["ai_scoring_gate"],
        outputs["ai_layer_readiness"],
    )
    outputs["findings"], outputs["ai_finding_merge"] = merge_ai_findings_for_engine(
        findings,
        outputs["ai_scoring_gate"],
        outputs["ai_scoring_gate_validation"],
    )
    outputs["findings"], outputs["post_ai_plan_finalization"] = finalize_findings_from_execution_plan(
        outputs["findings"],
        outputs["execution_plan"],
    )
    outputs["findings"], outputs["confidence_ceiling_adjustments"] = (
        _apply_execution_plan_confidence_ceilings(
            outputs["findings"],
            outputs["execution_plan"],
        )
    )
    outputs["engine_decision_validation"] = validate_findings_against_execution_plan(
        outputs["findings"],
        outputs["execution_plan"],
    ).to_dict()
    outputs["engine_assessment"] = build_engine_assessment(
        outputs["findings"],
        outputs["execution_plan"],
    )
    outputs["audit_engine_ledger"] = build_audit_engine_ledger(
        outputs["execution_plan"],
        outputs.get("clause_execution"),
        outputs["engine_assessment"],
        outputs.get("ai_task_plan"),
        outputs.get("ai_execution"),
    )
    outputs["engine_coverage_matrix"] = build_engine_coverage_matrix(
        outputs["execution_plan"],
        clause_execution=outputs.get("clause_execution"),
        engine_assessment=outputs["engine_assessment"],
        ai_task_plan=outputs.get("ai_task_plan"),
        ai_execution=outputs.get("ai_execution"),
    )
    outputs["official_clause_mapping"] = build_official_clause_mapping(
        outputs["execution_plan"],
        evidence_graph=outputs["evidence_graph"],
        clause_execution=outputs.get("clause_execution"),
        engine_assessment=outputs["engine_assessment"],
        ai_task_plan=outputs.get("ai_task_plan"),
        ai_execution=outputs.get("ai_execution"),
    )
    outputs["score"] = score_finding_records(
        outputs["engine_assessment"]["accepted_findings"]
    )
    outputs["official_88_clause_audit"] = build_official_88_clause_audit_summary(
        outputs["audit_engine_ledger"],
        outputs["score"],
    )
    outputs["engine_trace"] = _build_engine_trace(outputs)
    return outputs
