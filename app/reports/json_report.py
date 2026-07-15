from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

from app.accessibility.rendered_analysis import analyze_rendered_accessibility
from app.accessibility.browser_evidence import build_clause_targeted_browser_evidence
from app.accessibility.coverage import build_accessibility_clause_coverage
from app.accessibility.external_engine import summarize_external_accessibility_analyses
from app.ai.benchmark_readiness import (
    build_runtime_ai_layer_status,
    load_configured_ai_layer_readiness,
)
from app.ai.deployment import build_ai_model_deployment_status
from app.ai.grounding import build_ai_audit_tasks
from app.ai.runner import run_ai_task_plan
from app.ai.review import build_ai_review_observations
from app.ai.scoring_gate import gate_ai_findings_for_scoring, validate_ai_scoring_gate
from app.ai.task_readiness import build_ai_task_readiness_matrix
from app.core.risk import enrich_finding_risk
from app.core.scoring import score_finding_records
from app.documents.evidence_plan import build_document_evidence_plan
from app.engine.audit_engine import build_engine_assessment
from app.engine.clause_mapping import build_official_clause_mapping
from app.engine.coverage import build_engine_coverage_matrix
from app.engine.decision_validator import validate_findings_against_execution_plan
from app.engine.executor_registry import validate_clause_executor_registry
from app.engine.ledger import build_audit_engine_ledger
from app.engine.official_summary import build_official_88_clause_audit_summary
from app.engine.planner import build_audit_execution_plan
from app.engine.validator import validate_execution_plan
from app.evidence.completeness import assess_evidence_completeness
from app.evidence.graph import build_evidence_graph
from app.evidence.validator import validate_evidence_graph
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog
from app.pipeline.audit_validation import validate_audit_findings


REPORT_SCHEMA_VERSION = "1.0"
SUMMARY_LIST_LIMIT = 25
COMPACT_ACCESSIBILITY_RULE_LIMIT = 100
COMPACT_EVIDENCE_IDS_PER_CLAUSE = 10
COMPACT_EVIDENCE_LOCATIONS_PER_FINDING = 10
COMPACT_AI_TASK_LIMIT = 50
COMPACT_AI_EXECUTION_ITEM_LIMIT = 25


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _count_by(findings: list[dict], key: str) -> dict[str, int]:
    return dict(Counter(str(finding.get(key, "unknown")) for finding in findings))


def _group_findings_by_domain(findings: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for finding in findings:
        grouped[str(finding.get("domain", "unknown"))].append(finding)
    return dict(grouped)


def _compact_finding(finding: dict[str, Any]) -> dict[str, Any]:
    allowed_keys = {
        "clause_id",
        "domain",
        "title",
        "status",
        "severity",
        "official_importance",
        "official_importance_label",
        "observed_risk_level",
        "observed_risk_label",
        "method",
        "automation_level",
        "confidence",
        "evidence",
        "fix",
        "reference",
        "manual_review_reason",
        "evidence_locations",
        "metadata",
    }
    compact = {key: finding.get(key) for key in allowed_keys if key in finding}
    grounding = finding.get("clause_grounding")
    if isinstance(grounding, dict):
        compact["clause_grounding"] = {
            "clause_id": grounding.get("clause_id"),
            "title": grounding.get("title"),
            "domain": grounding.get("domain"),
            "gigw_reference": grounding.get("gigw_reference"),
            "primary_method": grounding.get("primary_method"),
            "confidence_ceiling": grounding.get("confidence_ceiling"),
            "mapping_basis": grounding.get("mapping_basis"),
        }
    evidence_locations = compact.get("evidence_locations")
    if isinstance(evidence_locations, list):
        compact["evidence_location_count"] = len(evidence_locations)
        compact["evidence_locations_truncated"] = len(evidence_locations) > COMPACT_EVIDENCE_LOCATIONS_PER_FINDING
        compact["evidence_locations"] = evidence_locations[:COMPACT_EVIDENCE_LOCATIONS_PER_FINDING]
    metadata = compact.get("metadata")
    if isinstance(metadata, dict):
        compact["metadata"] = {
            key: metadata.get(key)
            for key in (
                "source",
                "source_layer",
                "evidence_id",
                "page_url",
                "adapter_id",
                "provenance",
            )
            if key in metadata
        }
    return compact


def _limit_summary_lists(summary: dict[str, Any]) -> dict[str, Any]:
    """Keep dashboard summaries bounded while preserving counts and full artifacts.

    Full finding/evidence records are still written as dedicated audit artifacts.
    The report JSON loaded by Streamlit should stay small enough to render
    interactively after large 100-page crawls.
    """

    compact = dict(summary)
    for key in (
        "manual_review_required",
        "critical_failures",
        "critical_importance_pending_review",
    ):
        values = compact.get(key)
        if isinstance(values, list):
            compact[f"{key}_count"] = len(values)
            compact[f"{key}_truncated"] = len(values) > SUMMARY_LIST_LIMIT
            compact[key] = values[:SUMMARY_LIST_LIMIT]
    return compact


def _compact_evidence_graph(evidence_graph: dict[str, Any] | None, findings: list[dict]) -> dict[str, Any]:
    if not evidence_graph:
        return {}
    finding_clause_ids = {str(finding.get("clause_id")) for finding in findings if finding.get("clause_id")}
    clause_links = []
    for link in evidence_graph.get("clause_evidence_links") or []:
        if not isinstance(link, dict):
            continue
        clause_id = str(link.get("clause_id") or "")
        mapping_basis = str(link.get("mapping_basis") or "")
        is_supporting_evidence_link = mapping_basis in {
            "external_accessibility_wcag_supporting_evidence",
        }
        if clause_id not in finding_clause_ids and not is_supporting_evidence_link:
            continue
        evidence_ids = list(link.get("evidence_ids") or [])
        clause_links.append(
            {
                **link,
                "evidence_ids": evidence_ids[:COMPACT_EVIDENCE_IDS_PER_CLAUSE],
                "evidence_id_count": len(evidence_ids),
                "evidence_ids_truncated": len(evidence_ids) > COMPACT_EVIDENCE_IDS_PER_CLAUSE,
            }
        )
    linked_evidence_ids = {
        str(evidence_id)
        for link in clause_links
        for evidence_id in (link.get("evidence_ids") or [])
    }
    evidence_items = []
    for item in evidence_graph.get("evidence_items") or []:
        if not isinstance(item, dict) or str(item.get("evidence_id")) not in linked_evidence_ids:
            continue
        evidence_items.append(
            {
                "evidence_id": item.get("evidence_id"),
                "evidence_type": item.get("evidence_type"),
                "source_layer": item.get("source_layer"),
                "summary": item.get("summary"),
                "page_url": item.get("page_url"),
                "key": item.get("key"),
                "value": item.get("value"),
                "confidence": item.get("confidence"),
                "evidence_quality": item.get("evidence_quality"),
                "collected_at": item.get("collected_at"),
            }
        )
    return {
        "schema_version": evidence_graph.get("schema_version"),
        "generated_at": evidence_graph.get("generated_at"),
        "audit_url": evidence_graph.get("audit_url"),
        "summary": evidence_graph.get("summary", {}),
        "clause_evidence_links": clause_links,
        "evidence_items": evidence_items,
        "compact": True,
        "compact_note": (
            "This dashboard report includes only evidence items linked to displayed findings. "
            "The complete evidence graph is persisted separately as an audit artifact."
        ),
    }


def _compact_external_accessibility_analyses(
    analyses: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    compact_analyses: list[dict[str, Any]] = []
    emitted_rules = 0
    for analysis in analyses or []:
        if not isinstance(analysis, dict):
            continue
        compact_rules = []
        for rule in analysis.get("rules") or []:
            if emitted_rules >= COMPACT_ACCESSIBILITY_RULE_LIMIT:
                break
            if not isinstance(rule, dict) or rule.get("status") not in {"violation", "incomplete"}:
                continue
            nodes = list(rule.get("nodes") or [])
            compact_rules.append(
                {
                    "page_url": rule.get("page_url"),
                    "status": rule.get("status"),
                    "impact": rule.get("impact"),
                    "rule_id": rule.get("rule_id"),
                    "title": rule.get("title"),
                    "related_gigw_clauses": rule.get("related_gigw_clauses") or [],
                    "nodes": nodes[:5],
                    "node_count": len(nodes),
                }
            )
            emitted_rules += 1
        if compact_rules:
            compact_analyses.append(
                {
                    "page_url": analysis.get("page_url"),
                    "status": analysis.get("status"),
                    "summary": analysis.get("summary"),
                    "rules": compact_rules,
                    "compact": True,
                }
            )
        if emitted_rules >= COMPACT_ACCESSIBILITY_RULE_LIMIT:
            break
    return compact_analyses


def _compact_ai_task(task: dict[str, Any]) -> dict[str, Any]:
    evidence_ids = list(task.get("evidence_ids") or [])
    retrieval_context = task.get("retrieval_context") or {}
    primary_clause = retrieval_context.get("primary_clause") or {}
    processing_layers = task.get("processing_layers") or {}
    judgement_rubric = task.get("judgement_rubric") or {}
    return {
        "task_id": task.get("task_id"),
        "clause_id": task.get("clause_id"),
        "domain": task.get("domain"),
        "title": task.get("title"),
        "primary_method": task.get("primary_method"),
        "ai_roles": task.get("ai_roles") or [],
        "processing_layers": processing_layers,
        "judgement_rubric": {
            "rubric_id": judgement_rubric.get("rubric_id"),
            "judgement_layer": judgement_rubric.get("judgement_layer"),
            "clause_scope": judgement_rubric.get("clause_scope"),
        },
        "judgement_layer": (processing_layers.get("judgement") or {}).get("layer"),
        "retrieval_grounding_enabled": bool(
            (processing_layers.get("retrieval_grounding") or {}).get("enabled")
        ),
        "ready_for_ai": bool(task.get("ready_for_ai")),
        "blocked_reasons": task.get("blocked_reasons") or [],
        "evidence_ids": evidence_ids[:COMPACT_EVIDENCE_IDS_PER_CLAUSE],
        "evidence_id_count": len(evidence_ids),
        "evidence_ids_truncated": len(evidence_ids) > COMPACT_EVIDENCE_IDS_PER_CLAUSE,
        "visual_input_count": len(task.get("visual_inputs") or []),
        "allowed_output_statuses": task.get("allowed_output_statuses") or [],
        "allowed_final_statuses": task.get("allowed_final_statuses") or [],
        "confidence_ceiling": task.get("confidence_ceiling"),
        "retrieved_primary_clause_id": primary_clause.get("clause_id"),
        "retrieval_policy": retrieval_context.get("retrieval_policy"),
        "retrieval_context_hash": (retrieval_context.get("provenance") or {}).get(
            "retrieval_context_hash"
        ),
        "catalog_record_hash": task.get("catalog_record_hash"),
    }


def _compact_ai_task_plan(ai_task_plan: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(ai_task_plan, dict):
        return {}
    tasks = [
        _compact_ai_task(task)
        for task in ai_task_plan.get("tasks") or []
        if isinstance(task, dict)
    ]
    return {
        "schema_version": ai_task_plan.get("schema_version"),
        "task_count": ai_task_plan.get("task_count", len(tasks)),
        "ready_task_count": ai_task_plan.get("ready_task_count", 0),
        "blocked_task_count": ai_task_plan.get("blocked_task_count", 0),
        "summary": ai_task_plan.get("summary") or {},
        "tasks": tasks[:COMPACT_AI_TASK_LIMIT],
        "task_sample_count": min(len(tasks), COMPACT_AI_TASK_LIMIT),
        "task_sample_truncated_count": max(0, len(tasks) - COMPACT_AI_TASK_LIMIT),
        "compact": True,
        "compact_note": (
            "AI task samples preserve official clause grounding, retrieval context, "
            "evidence IDs, readiness, and allowed output policy. Full task packets "
            "remain in the full audit artifact."
        ),
    }


def _compact_ai_execution_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": item.get("task_id"),
        "clause_id": item.get("clause_id"),
        "reasons": item.get("reasons") or [],
        "warnings": item.get("warnings") or [],
        "candidate_status": (item.get("candidate") or {}).get("status"),
        "provenance": {
            key: (item.get("provenance") or {}).get(key)
            for key in (
                "task_hash",
                "evidence_packet_hash",
                "retrieval_context_hash",
                "candidate_hash",
                "validation_hash",
            )
            if key in (item.get("provenance") or {})
        },
    }


def _compact_ai_execution_manifest(manifest: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(manifest, dict):
        return {}
    records = [
        {
            "task_id": record.get("task_id"),
            "clause_id": record.get("clause_id"),
            "domain": record.get("domain"),
            "primary_method": record.get("primary_method"),
            "judgement_layer": record.get("judgement_layer"),
            "ai_roles": record.get("ai_roles") or [],
            "outcome": record.get("outcome"),
            "status": record.get("status"),
            "confidence": record.get("confidence"),
            "ready_for_ai": record.get("ready_for_ai"),
            "evidence_id_count": record.get("evidence_id_count", 0),
            "visual_input_count": record.get("visual_input_count", 0),
            "reasons": record.get("reasons") or [],
            "warnings": record.get("warnings") or [],
            "provenance": {
                key: (record.get("provenance") or {}).get(key)
                for key in (
                    "request_hash",
                    "task_hash",
                    "evidence_packet_hash",
                    "retrieval_context_hash",
                    "candidate_hash",
                    "validation_hash",
                )
                if key in (record.get("provenance") or {})
            },
        }
        for record in manifest.get("records") or []
        if isinstance(record, dict)
    ]
    return {
        "schema_version": manifest.get("schema_version"),
        "task_count": manifest.get("task_count", len(records)),
        "outcome_counts": manifest.get("outcome_counts") or {},
        "judgement_layer_counts": manifest.get("judgement_layer_counts") or {},
        "ai_role_counts": manifest.get("ai_role_counts") or {},
        "accepted_task_ids": list(manifest.get("accepted_task_ids") or [])[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "blocked_or_rejected_task_ids": list(
            manifest.get("blocked_or_rejected_task_ids") or []
        )[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "records": records[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "record_sample_truncated_count": max(0, len(records) - COMPACT_AI_EXECUTION_ITEM_LIMIT),
        "manifest_note": manifest.get("manifest_note"),
        "compact": True,
    }


def _compact_ai_execution(ai_execution: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(ai_execution, dict):
        return {}
    accepted_findings = [
        _compact_finding(finding)
        for finding in ai_execution.get("accepted_findings") or []
        if isinstance(finding, dict)
    ]
    abstentions = [
        _compact_ai_execution_item(item)
        for item in ai_execution.get("abstentions") or []
        if isinstance(item, dict)
    ]
    rejected_outputs = [
        _compact_ai_execution_item(item)
        for item in ai_execution.get("rejected_outputs") or []
        if isinstance(item, dict)
    ]
    skipped_tasks = [
        _compact_ai_execution_item(item)
        for item in ai_execution.get("skipped_tasks") or []
        if isinstance(item, dict)
    ]
    return {
        "schema_version": ai_execution.get("schema_version"),
        "adapter_id": ai_execution.get("adapter_id"),
        "input_task_count": ai_execution.get("input_task_count", 0),
        "summary": ai_execution.get("summary") or {},
        "execution_manifest": _compact_ai_execution_manifest(
            ai_execution.get("execution_manifest")
        ),
        "accepted_findings": accepted_findings[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "abstentions": abstentions[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "rejected_outputs": rejected_outputs[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "skipped_tasks": skipped_tasks[:COMPACT_AI_EXECUTION_ITEM_LIMIT],
        "accepted_finding_sample_truncated_count": max(
            0, len(accepted_findings) - COMPACT_AI_EXECUTION_ITEM_LIMIT
        ),
        "abstention_sample_truncated_count": max(
            0, len(abstentions) - COMPACT_AI_EXECUTION_ITEM_LIMIT
        ),
        "rejected_output_sample_truncated_count": max(
            0, len(rejected_outputs) - COMPACT_AI_EXECUTION_ITEM_LIMIT
        ),
        "skipped_task_sample_truncated_count": max(
            0, len(skipped_tasks) - COMPACT_AI_EXECUTION_ITEM_LIMIT
        ),
        "compact": True,
        "compact_note": (
            "AI execution samples preserve validation outcomes and provenance hashes. "
            "Only validated, evidence-cited model outputs can become findings."
        ),
    }


def build_compact_json_report(json_report: dict[str, Any]) -> dict[str, Any]:
    """Return the bounded report payload intended for dashboard loading.

    The full audit evidence remains available through artifact files referenced
    from the compact report. This prevents large audits from producing 100MB+
    dashboard JSON files while keeping the audit trail intact.
    """

    findings = [_compact_finding(finding) for finding in json_report.get("findings") or []]
    summary = _limit_summary_lists(json_report.get("summary") or {})
    for key in (
        "manual_review_required",
        "critical_failures",
        "critical_importance_pending_review",
    ):
        if isinstance(summary.get(key), list):
            summary[key] = [_compact_finding(finding) for finding in summary[key]]
    audit = dict(json_report.get("audit") or {})
    existing_score = dict(audit.get("score") or {})
    if "tested_compliance_score" not in existing_score and findings:
        existing_score = score_finding_records(findings)
    elif "tested_compliance_score" in existing_score and existing_score.get("compliance_score") is None:
        existing_score["compliance_score"] = existing_score.get("tested_compliance_score")
    audit["score"] = existing_score
    compact = {
        "schema_version": json_report.get("schema_version"),
        "generated_at": json_report.get("generated_at"),
        "audit": audit,
        "summary": summary,
        "findings_by_domain": _group_findings_by_domain(findings),
        "findings": findings,
        "evidence_graph": _compact_evidence_graph(json_report.get("evidence_graph"), findings),
        "ai_task_plan": _compact_ai_task_plan(json_report.get("ai_task_plan")),
        "ai_task_readiness": json_report.get("ai_task_readiness"),
        "ai_execution": _compact_ai_execution(json_report.get("ai_execution")),
        "ai_layer_readiness": json_report.get("ai_layer_readiness"),
        "ai_model_deployment": json_report.get("ai_model_deployment"),
        "ai_scoring_gate": json_report.get("ai_scoring_gate"),
        "ai_review_observations": json_report.get("ai_review_observations"),
        "ai_finding_merge": json_report.get("ai_finding_merge"),
        "external_accessibility_analyses": _compact_external_accessibility_analyses(
            json_report.get("external_accessibility_analyses")
        ),
        "accessibility_clause_coverage": json_report.get("accessibility_clause_coverage"),
        "artifacts": json_report.get("artifacts"),
        "artifact_integrity": json_report.get("artifact_integrity"),
        "audit_validation": json_report.get("audit_validation"),
        "evidence_graph_validation": json_report.get("evidence_graph_validation"),
        "engine_decision_validation": json_report.get("engine_decision_validation"),
        "ai_scoring_gate_validation": json_report.get("ai_scoring_gate_validation"),
        "audit_engine_ledger": json_report.get("audit_engine_ledger"),
        "engine_coverage_matrix": json_report.get("engine_coverage_matrix"),
        "clause_executor_registry": json_report.get("clause_executor_registry"),
        "compact_report": True,
        "compact_report_note": (
            "Heavy raw evidence is stored in linked artifact files. This report is the "
            "bounded dashboard payload for interactive review."
        ),
    }
    return compact


def _attach_clause_grounding(findings: list[dict]) -> list[dict]:
    catalog = get_clause_catalog()
    automation_by_id = {
        str(entry.get("clause_id")): entry
        for entry in load_automation_matrix().get("entries", [])
        if isinstance(entry, dict)
    }
    grounded_findings: list[dict] = []
    for finding in findings:
        grounded = enrich_finding_risk(finding)
        clause_id = str(finding.get("clause_id") or "")
        clause = catalog.get(clause_id) if clause_id else None
        if clause is None:
            grounded["clause_grounding"] = None
        else:
            automation = automation_by_id.get(clause_id) or {}
            grounded["clause_grounding"] = {
                "clause_id": clause.clause_id,
                "title": clause.title,
                "domain": clause.domain.value,
                "gigw_reference": clause.gigw_reference,
                "statement": clause.statement,
                "developer_action": clause.developer_action,
                "evaluator_action": clause.evaluator_action,
                "required_evidence": list(automation.get("required_evidence") or []),
                "primary_method": automation.get("primary_method"),
                "confidence_ceiling": automation.get("confidence_ceiling"),
                "mapping_basis": "exact_clause_id",
            }
        grounded_findings.append(grounded)
    return grounded_findings


def _build_coverage_summary(findings: list[dict]) -> dict[str, Any]:
    matrix = load_automation_matrix()
    entries = list(matrix.get("entries", []))
    finding_clause_ids = {str(finding.get("clause_id")) for finding in findings}
    implemented_entries = [
        entry
        for entry in entries
        if entry.get("implementation_status") in {"implemented", "partially_implemented"}
    ]
    active_clause_ids = {
        str(entry.get("clause_id"))
        for entry in implemented_entries
        if str(entry.get("clause_id")) in finding_clause_ids
    }

    return {
        "catalog_clause_count": len(entries),
        "current_finding_count": len(findings),
        "active_catalog_clause_count": len(active_clause_ids),
        "scored_finding_count": sum(
            1 for finding in findings if str(finding.get("status")) in {"pass", "fail"}
        ),
        "catalog_judgement_coverage_percent": round(
            (
                sum(1 for finding in findings if str(finding.get("status")) in {"pass", "fail"})
                / len(entries)
            )
            * 100,
            2,
        )
        if entries
        else 0,
        "implementation_counts": dict(Counter(str(entry.get("implementation_status")) for entry in entries)),
        "primary_method_counts": dict(Counter(str(entry.get("primary_method")) for entry in entries)),
        "active_clause_ids": sorted(active_clause_ids),
        "coverage_note": (
            "Current report findings are produced by implemented/partial scanners. "
            "The full official catalog is larger and includes planned and backend-required checks."
        ),
    }


def _build_confidence_summary(findings: list[dict], crawl: dict[str, Any] | None) -> dict[str, Any]:
    severity_weights = {
        "critical": 1.25,
        "major": 1.0,
        "minor": 0.75,
        "info": 0.5,
    }
    confidence_items: list[tuple[float, float, dict]] = []
    for finding in findings:
        confidence = finding.get("confidence")
        if not isinstance(confidence, int | float):
            continue
        weight = severity_weights.get(str(finding.get("severity")), 1.0)
        confidence_items.append((float(confidence), weight, finding))

    if not confidence_items:
        return {
            "cumulative_confidence_score": 0,
            "average_finding_confidence": 0,
            "minimum_finding_confidence": 0,
            "low_confidence_threshold": 0.75,
            "low_confidence_count": 0,
            "low_confidence_findings": [],
            "crawl_confidence_factor": 0,
            "confidence_note": "No finding confidence values were available.",
        }

    weighted_total = sum(confidence * weight for confidence, weight, _finding in confidence_items)
    total_weight = sum(weight for _confidence, weight, _finding in confidence_items)
    weighted_average = weighted_total / total_weight if total_weight else 0
    average = sum(confidence for confidence, _weight, _finding in confidence_items) / len(confidence_items)
    minimum = min(confidence for confidence, _weight, _finding in confidence_items)

    crawl_status = (crawl or {}).get("status")
    crawl_factor = {
        "completed": 1.0,
        "partial": 0.9,
        "failed": 0.35,
    }.get(str(crawl_status), 0.85 if crawl else 0.75)
    low_confidence_threshold = 0.75
    low_confidence_findings = [
        {
            "clause_id": str(finding.get("clause_id")),
            "title": finding.get("title"),
            "confidence": confidence,
            "method": finding.get("method"),
            "status": finding.get("status"),
        }
        for confidence, _weight, finding in confidence_items
        if confidence < low_confidence_threshold
    ]

    return {
        "cumulative_confidence_score": round(weighted_average * crawl_factor * 100, 2),
        "average_finding_confidence": round(average * 100, 2),
        "minimum_finding_confidence": round(minimum * 100, 2),
        "low_confidence_threshold": low_confidence_threshold,
        "low_confidence_count": len(low_confidence_findings),
        "low_confidence_findings": low_confidence_findings,
        "crawl_confidence_factor": crawl_factor,
        "confidence_note": (
            "Audit confidence measures strength of evidence and method reliability. "
            "It is separate from the compliance score."
        ),
    }


def _build_crawl_summary(crawl: dict[str, Any] | None) -> dict[str, Any]:
    if not crawl:
        return {
            "status": "not_available",
            "completed_pages": 0,
            "attempted_pages": 0,
            "skipped_urls": 0,
            "errors": 0,
            "completeness_note": "No crawl snapshot was attached to this report.",
        }

    pages = crawl.get("pages") or []
    skipped_urls = crawl.get("skipped_urls") or []
    errors = crawl.get("errors") or []
    skipped_reason_counts = dict(
        Counter(
            str(skipped.get("reason", "unknown"))
            for skipped in skipped_urls
            if isinstance(skipped, dict)
        )
    )
    skipped_reason_code_counts = dict(
        Counter(
            str(skipped.get("reason_code", "unknown"))
            for skipped in skipped_urls
            if isinstance(skipped, dict)
        )
    )
    completed_pages = [
        page
        for page in pages
        if isinstance(page, dict) and page.get("status") == "completed"
    ]
    browser_profile_pages = [
        page
        for page in pages
        if isinstance(page, dict) and page.get("request_profile") == "browser_compatible"
    ]
    frontier_urls = crawl.get("frontier_urls", [])
    stop_reason = crawl.get("stop_reason")
    config = crawl.get("config") or {}
    crawl_recovery = config.get("crawl_recovery") if isinstance(config.get("crawl_recovery"), dict) else {}
    error_samples = [str(error) for error in errors[:10]]
    failed_page_samples = [
        {
            "requested_url": page.get("requested_url"),
            "final_url": page.get("final_url"),
            "status": page.get("status"),
            "http_status_code": page.get("http_status_code"),
            "error": page.get("error"),
            "request_profile": page.get("request_profile"),
        }
        for page in pages
        if isinstance(page, dict) and page.get("status") != "completed"
    ][:10]
    http_crawl_unavailable = (
        stop_reason == "rendered_seed_fallback_after_http_failure"
        or "http_crawl_unavailable" in (crawl.get("limits_reached") or [])
    )
    return {
        "status": crawl.get("status"),
        "stop_reason": stop_reason,
        "completed_pages": len(completed_pages),
        "attempted_pages": len(pages),
        "skipped_urls": len(skipped_urls),
        "skipped_reason_counts": skipped_reason_counts,
        "skipped_reason_code_counts": skipped_reason_code_counts,
        "errors": len(errors),
        "error_samples": error_samples,
        "failed_page_samples": failed_page_samples,
        "http_crawl_unavailable": http_crawl_unavailable,
        "crawl_recovery": crawl_recovery,
        "browser_profile_pages": len(browser_profile_pages),
        "max_pages": config.get("max_pages"),
        "max_depth": config.get("max_depth"),
        "discovered_url_count": crawl.get("discovered_url_count", 0),
        "frontier_url_count": crawl.get("frontier_url_count", 0),
        "frontier_urls": frontier_urls[:50],
        "frontier_sample_truncated": len(frontier_urls) > 50,
        "frontier_note": (
            "The crawl frontier contains eligible discovered URLs that were not fetched before "
            "the configured page or time boundary. They are preserved for crawl resume."
            if frontier_urls
            else "No eligible discovered URLs remain waiting in the crawl frontier."
        ),
        "scope_classification": (
            "bounded_sample"
            if stop_reason in {"max_pages_reached", "time_budget_exceeded"}
            else "queue_exhausted"
            if stop_reason == "queue_exhausted"
            else "interrupted"
        ),
        "limits_reached": crawl.get("limits_reached", []),
        "crawl_duration_seconds": crawl.get("crawl_duration_seconds"),
        "page_status_counts": crawl.get("page_status_counts", {}),
        "crawl_discovery_omitted_link_count": sum(
            int(((page.get("signals") or {}).get("crawl_discovery_omitted_link_count") or 0))
            for page in completed_pages
        ),
        "completeness_note": (
            "Primary HTTP crawl failed and the audit recovered only browser-rendered seed evidence. "
            "Treat page coverage as limited until the HTTP crawl is retried or the network/DNS issue is resolved."
            if http_crawl_unavailable
            else
            "Crawl status affects audit confidence. Page-level findings remain mapped "
            "to collected evidence even when the crawl is partial."
        ),
    }


def _build_render_summary(rendered_evidence: dict[str, Any] | None) -> dict[str, Any]:
    if not rendered_evidence:
        return {
            "status": "not_requested",
            "screenshot_available": False,
            "render_note": "Rendered-page evidence was not requested for this audit.",
        }

    return {
        "status": rendered_evidence.get("status"),
        "screenshot_available": bool(rendered_evidence.get("screenshot_path")),
        "accessibility_snapshot_available": bool(rendered_evidence.get("accessibility_snapshot")),
        "final_url": rendered_evidence.get("final_url"),
        "title": rendered_evidence.get("title"),
        "viewport": rendered_evidence.get("viewport"),
        "link_count": len(rendered_evidence.get("links") or []),
        "image_count": len(rendered_evidence.get("images") or []),
        "form_count": len(rendered_evidence.get("forms") or []),
        "focusable_count": len(rendered_evidence.get("focusable_elements") or []),
        "heading_count": len(rendered_evidence.get("headings") or []),
        "landmark_count": len(rendered_evidence.get("landmarks") or []),
        "console_message_count": len(rendered_evidence.get("console_messages") or []),
        "page_error_count": len(rendered_evidence.get("page_errors") or []),
        "dom_summary": rendered_evidence.get("dom_summary") or {},
        "render_note": (
            "Rendered evidence supports future browser, accessibility-tree, screenshot, "
            "VLM and JavaScript-heavy page checks. It is separate from static HTTP crawl evidence."
        ),
    }


def _build_rendered_pages_summary(rendered_pages: list[dict[str, Any]] | None) -> dict[str, Any]:
    if not rendered_pages:
        return {
            "status": "not_requested",
            "page_count": 0,
            "completed_count": 0,
            "screenshot_count": 0,
            "status_counts": {},
            "rendered_page_note": "Multi-page rendered evidence was not requested for this audit.",
        }
    status_counts = Counter(str(page.get("status", "unknown")) for page in rendered_pages)
    unique_target_urls = {
        str(page.get("requested_url") or page.get("final_url"))
        for page in rendered_pages
        if page.get("requested_url") or page.get("final_url")
    }
    completed_target_urls = {
        str(page.get("requested_url") or page.get("final_url"))
        for page in rendered_pages
        if page.get("status") == "completed"
        and (page.get("requested_url") or page.get("final_url"))
    }
    browser_engine_status_counts = Counter(
        (
            str((page.get("diagnostics") or {}).get("renderer") or "unknown").removeprefix("playwright."),
            str(page.get("status") or "unknown"),
        )
        for page in rendered_pages
    )
    total_focusable_count = sum(
        len(page.get("focusable_elements") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    responsive_snapshot_count = sum(
        len(page.get("responsive_snapshots") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    interaction_trace_count = sum(
        1
        for page in rendered_pages
        if (page.get("interaction_trace") or {}).get("status") == "completed"
    )
    rendered_media_count = sum(
        len(page.get("media_elements") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    regional_text_sample_count = sum(
        len(page.get("regional_text_evidence") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    regional_text_capture_count = sum(
        1
        for page in rendered_pages
        if isinstance(page, dict) and page.get("regional_text_evidence")
    )
    browser_scenario_count = sum(
        len(page.get("browser_scenarios") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    network_event_count = sum(
        len(page.get("network_events") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    failed_network_request_count = sum(
        1
        for page in rendered_pages
        if isinstance(page, dict)
        for event in page.get("network_events") or []
        if event.get("event") == "request_failed"
        or (isinstance(event.get("status"), int) and int(event["status"]) >= 400)
    )
    javascript_page_error_count = sum(
        len(page.get("page_errors") or [])
        for page in rendered_pages
        if isinstance(page, dict)
    )
    console_error_count = sum(
        1
        for page in rendered_pages
        if isinstance(page, dict)
        for message in page.get("console_messages") or []
        if str(message.get("type") or "").lower() == "error"
    )
    dom_focusable_count = sum(
        int((page.get("dom_summary") or {}).get("focusable_count") or 0)
        for page in rendered_pages
        if isinstance(page, dict)
    )
    rendered_signal_counts = {
        key: sum(
            int((page.get("rendered_signals") or {}).get(key) or 0)
            for page in rendered_pages
            if isinstance(page, dict)
        )
        for key in (
            "table_count",
            "iframe_count",
            "svg_count",
            "form_controls_missing_labels",
            "data_tables_missing_caption_count",
            "iframes_missing_accessible_name_count",
            "svg_missing_accessible_text_count",
        )
    }
    return {
        "status": "completed" if status_counts.get("completed", 0) == len(rendered_pages) else "partial",
        "page_count": len(rendered_pages),
        "render_attempt_count": len(rendered_pages),
        "unique_target_page_count": len(unique_target_urls),
        "unique_completed_page_count": len(completed_target_urls),
        "completed_count": status_counts.get("completed", 0),
        "screenshot_count": sum(1 for page in rendered_pages if page.get("screenshot_path")),
        "responsive_snapshot_count": responsive_snapshot_count,
        "interaction_trace_count": interaction_trace_count,
        "rendered_media_count": rendered_media_count,
        "regional_text_sample_count": regional_text_sample_count,
        "regional_text_capture_count": regional_text_capture_count,
        "browser_scenario_count": browser_scenario_count,
        "network_event_count": network_event_count,
        "failed_network_request_count": failed_network_request_count,
        "javascript_page_error_count": javascript_page_error_count,
        "console_error_count": console_error_count,
        "render_failure_count": len(rendered_pages) - status_counts.get("completed", 0),
        "focusable_count": total_focusable_count,
        "dom_focusable_count": dom_focusable_count,
        **rendered_signal_counts,
        "status_counts": dict(status_counts),
        "browser_engine_status_counts": {
            f"{engine}:{status}": count
            for (engine, status), count in sorted(browser_engine_status_counts.items())
        },
        "page_urls": [
            page.get("final_url") or page.get("requested_url")
            for page in rendered_pages
            if page.get("final_url") or page.get("requested_url")
        ],
        "rendered_page_note": (
            "Rendered evidence records one capture attempt per target page and browser engine. "
            "Unique target-page counts are reported separately from page-engine attempt counts. "
            "JavaScript page errors and console errors are emitted by the audited website; they "
            "are not pytest failures or auditor process errors."
        ),
    }


def _build_visual_input_summary(
    render_target_manifest: dict[str, Any] | None,
    vlm_screenshot_manifest: dict[str, Any] | None,
) -> dict[str, Any]:
    render_summary = render_target_manifest or {}
    vlm_summary = vlm_screenshot_manifest or {}
    return {
        "render_candidate_count": render_summary.get("candidate_count", 0),
        "render_target_count": render_summary.get("selected_count", 0),
        "screenshot_input_count": vlm_summary.get("screenshot_input_count", 0),
        "visual_clause_count": vlm_summary.get("visual_clause_count", 0),
        "visual_clause_ids": vlm_summary.get("visual_clause_ids", []),
        "status": vlm_summary.get("status", "not_available"),
        "visual_input_note": (
            (vlm_summary.get("summary") or {}).get("manifest_note")
            or render_summary.get("selection_note")
        ),
    }


def _build_accessibility_summary(accessibility_analysis: dict[str, Any] | None) -> dict[str, Any]:
    if not accessibility_analysis:
        return {
            "status": "not_requested",
            "check_count": 0,
            "fail_count": 0,
            "warning_count": 0,
            "analysis_note": "Rendered accessibility analysis was not requested.",
        }
    summary = accessibility_analysis.get("summary") or {}
    return {
        "status": accessibility_analysis.get("status"),
        "engine": accessibility_analysis.get("engine"),
        "check_count": summary.get("check_count", 0),
        "pass_count": summary.get("pass_count", 0),
        "fail_count": summary.get("fail_count", 0),
        "warning_count": summary.get("warning_count", 0),
        "not_checked_count": summary.get("not_checked_count", 0),
        "confidence": summary.get("confidence", 0),
        "analysis_note": summary.get("analysis_note"),
    }


def _build_external_accessibility_summary(
    external_accessibility_analyses: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    return summarize_external_accessibility_analyses(external_accessibility_analyses)


def _build_ocr_readiness_summary(ocr_readiness: dict[str, Any] | None) -> dict[str, Any]:
    if not ocr_readiness:
        return {
            "status": "not_checked",
            "ready_for_ocr": False,
            "python_adapter_available": False,
            "native_runtime_available": False,
            "errors": [],
            "readiness_note": "OCR runtime readiness was not checked for this audit.",
        }
    ready_for_ocr = bool(ocr_readiness.get("ready_for_ocr"))
    return {
        "status": "ready" if ready_for_ocr else "blocked",
        "ready_for_ocr": ready_for_ocr,
        "python_adapter_available": bool(ocr_readiness.get("python_adapter_available")),
        "native_runtime_available": bool(ocr_readiness.get("native_runtime_available")),
        "adapter_module": ocr_readiness.get("adapter_module"),
        "native_binary": ocr_readiness.get("native_binary"),
        "native_version": ocr_readiness.get("native_version"),
        "errors": list(ocr_readiness.get("errors") or [])[:5],
        "warnings": list(ocr_readiness.get("warnings") or [])[:5],
        "readiness_note": (
            "OCR is available for scanned document evidence."
            if ready_for_ocr
            else "OCR is not available; scanned document checks must remain blocked or text-layer only."
        ),
    }


def _build_document_summary(
    document_evidence_plan: dict[str, Any] | None,
    document_fetch: dict[str, Any] | None = None,
    ocr_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not document_evidence_plan:
        return {
            "status": "not_available",
            "document_count": 0,
            "content_extracted_count": 0,
            "requires_fetch_count": 0,
            "ocr_readiness": _build_ocr_readiness_summary(ocr_readiness),
            "document_note": "No document evidence plan was attached to this report.",
        }
    summary = document_evidence_plan.get("summary") or {}
    fetch_summary = (document_fetch or {}).get("summary") or {}
    return {
        "status": document_evidence_plan.get("status"),
        "document_count": summary.get("document_count", 0),
        "total_discovered_documents": summary.get("total_discovered_documents", 0),
        "truncated": summary.get("truncated", False),
        "content_extracted_count": fetch_summary.get(
            "content_extracted_count",
            summary.get("content_extracted_count", 0),
        ),
        "extracted_text_artifact_count": fetch_summary.get("extracted_text_artifact_count", 0),
        "extraction_status_counts": fetch_summary.get("extraction_status_counts", {}),
        "pdf_inspected_count": fetch_summary.get("pdf_inspected_count", 0),
        "tagged_pdf_indicated_count": fetch_summary.get("tagged_pdf_indicated_count", 0),
        "pdf_language_declared_count": fetch_summary.get("pdf_language_declared_count", 0),
        "ocr_recommended_count": fetch_summary.get("ocr_recommended_count", 0),
        "ocr_performed_count": fetch_summary.get("ocr_performed_count", 0),
        "ocr_readiness": _build_ocr_readiness_summary(ocr_readiness),
        "content_type_mismatch_count": fetch_summary.get("content_type_mismatch_count", 0),
        "fetched_count": fetch_summary.get("fetched_count", 0),
        "fetch_failed_count": fetch_summary.get("failed_count", 0),
        "fetch_attempted_count": fetch_summary.get("attempted_count", 0),
        "requires_fetch_count": summary.get("requires_fetch_count", 0),
        "document_type_counts": summary.get("document_type_counts", {}),
        "extension_counts": summary.get("extension_counts", {}),
        "planned_method_counts": summary.get("planned_method_counts", {}),
        "document_note": fetch_summary.get("document_fetch_note") or summary.get("evidence_note"),
    }


def _build_artifact_summary(artifact_manifest: dict[str, Any] | None) -> dict[str, Any]:
    if not artifact_manifest:
        return {
            "status": "not_available",
            "html_snapshot_count": 0,
            "text_snapshot_count": 0,
            "screenshot_count": 0,
            "file_count": 0,
            "artifact_note": "No persisted artifact manifest was attached to this report.",
        }
    return {
        "status": "available",
        "artifact_root": artifact_manifest.get("artifact_root"),
        "html_snapshot_count": len(artifact_manifest.get("html_snapshots") or []),
        "text_snapshot_count": len(artifact_manifest.get("text_snapshots") or []),
        "screenshot_count": len(artifact_manifest.get("screenshots") or []),
        "document_artifact_count": len(artifact_manifest.get("documents") or []),
        "file_count": len(artifact_manifest.get("files") or {}),
        "artifact_note": artifact_manifest.get("artifact_note"),
    }


def _build_security_summary(security_evidence: dict[str, Any] | None) -> dict[str, Any]:
    if not security_evidence:
        return {
            "status": "not_requested",
            "tls_status": "not_requested",
            "security_headers_status": "not_requested",
            "security_note": "Passive security/TLS evidence was not requested for this audit.",
        }
    summary = security_evidence.get("summary") or {}
    tls = security_evidence.get("tls") or {}
    headers = security_evidence.get("headers") or {}
    header_summary = headers.get("summary") or {}
    return {
        "status": "available",
        "tls_status": summary.get("tls_status") or tls.get("status"),
        "tls_version": summary.get("tls_version") or tls.get("tls_version"),
        "certificate_sha256": summary.get("certificate_sha256") or (tls.get("certificate") or {}).get("sha256"),
        "cipher": tls.get("cipher"),
        "security_headers_status": summary.get("security_headers_status") or headers.get("status"),
        "security_header_checked_page_count": headers.get("checked_page_count", 0),
        "security_header_present_counts": headers.get("present_counts", {}),
        "security_header_missing_counts": headers.get("missing_counts", {}),
        "all_pages_hsts": header_summary.get("all_pages_hsts"),
        "all_pages_csp": header_summary.get("all_pages_csp"),
        "security_note": summary.get("security_note"),
    }


def _build_link_check_summary(link_check: dict[str, Any] | None) -> dict[str, Any]:
    if not link_check:
        return {
            "status": "not_available",
            "checked_count": 0,
            "ok_count": 0,
            "broken_count": 0,
            "unverified_count": 0,
            "link_check_note": "No passive link-check evidence was attached to this report.",
        }
    summary = link_check.get("summary") or {}
    return {
        "status": link_check.get("status"),
        "discovered_link_count": summary.get("discovered_link_count", summary.get("target_count", 0)),
        "target_count": summary.get("target_count", 0),
        "checked_count": summary.get("checked_count", 0),
        "remaining_count": summary.get("remaining_count", 0),
        "truncated_count": summary.get("truncated_count", 0),
        "limit_reached": summary.get("limit_reached", False),
        "retried_link_count": summary.get("retried_link_count", 0),
        "ok_count": summary.get("ok_count", 0),
        "broken_count": summary.get("broken_count", 0),
        "unverified_count": summary.get("unverified_count", 0),
        "internal_count": summary.get("internal_count", 0),
        "external_count": summary.get("external_count", 0),
        "status_counts": summary.get("status_counts", {}),
        "broken_by_source": summary.get("broken_by_source", {}),
        "link_check_note": summary.get("link_check_note"),
    }


def _build_browser_evidence_summary(browser_evidence: dict[str, Any] | None) -> dict[str, Any]:
    if not browser_evidence:
        return {
            "status": "not_available",
            "observation_count": 0,
            "related_clause_count": 0,
            "evidence_note": "No clause-targeted browser evidence was attached to this report.",
        }
    summary = browser_evidence.get("summary") or {}
    return {
        "status": browser_evidence.get("status"),
        "attempted_render_count": summary.get("attempted_render_count", 0),
        "rendered_page_count": summary.get("rendered_page_count", 0),
        "completed_render_count": summary.get("completed_render_count", 0),
        "unique_rendered_page_count": summary.get("unique_rendered_page_count", 0),
        "cross_engine_comparison_count": summary.get("cross_engine_comparison_count", 0),
        "observation_count": summary.get("observation_count", 0),
        "status_counts": summary.get("status_counts", {}),
        "related_clause_count": summary.get("related_clause_count", 0),
        "related_clause_ids": summary.get("related_clause_ids", []),
        "evidence_note": summary.get("evidence_note"),
    }


def _build_multilingual_pair_summary(manifest: dict[str, Any] | None) -> dict[str, Any]:
    if not manifest:
        return {
            "status": "not_available",
            "pair_count": 0,
            "completed_pair_count": 0,
            "unresolved_pair_count": 0,
            "evidence_note": "No explicit multilingual page-pair manifest was attached.",
        }
    summary = manifest.get("summary") or {}
    return {
        "status": manifest.get("status"),
        "pair_count": summary.get("pair_count", 0),
        "completed_pair_count": summary.get("completed_pair_count", 0),
        "unresolved_pair_count": summary.get("unresolved_pair_count", 0),
        "reciprocal_pair_count": summary.get("reciprocal_pair_count", 0),
        "target_language_counts": summary.get("target_language_counts", {}),
        "status_counts": summary.get("status_counts", {}),
        "evidence_note": summary.get("evidence_note"),
    }


def _build_rendered_link_discovery_summary(
    rendered_link_discovery: dict[str, Any] | None,
) -> dict[str, Any]:
    if not rendered_link_discovery:
        return {
            "status": "not_available",
            "rendered_only_link_count": 0,
            "internal_rendered_only_link_count": 0,
            "discovery_note": "No rendered-link discovery manifest was attached.",
        }
    second_pass = rendered_link_discovery.get("second_pass") or {}
    return {
        "status": rendered_link_discovery.get("status"),
        "rendered_unique_link_count": rendered_link_discovery.get("rendered_unique_link_count", 0),
        "rendered_only_link_count": rendered_link_discovery.get("rendered_only_link_count", 0),
        "internal_rendered_only_link_count": rendered_link_discovery.get("internal_rendered_only_link_count", 0),
        "external_rendered_only_link_count": rendered_link_discovery.get("external_rendered_only_link_count", 0),
        "second_pass_status": second_pass.get("status", "not_requested"),
        "second_pass_completed_page_count": second_pass.get("completed_page_count", 0),
        "second_pass_remaining_target_count": second_pass.get("remaining_target_count", 0),
        "discovery_note": rendered_link_discovery.get("discovery_note"),
    }


def _build_soft_404_summary(soft_404_evidence: dict[str, Any] | None) -> dict[str, Any]:
    if not soft_404_evidence:
        return {
            "status": "not_requested",
            "confirmed_count": 0,
            "suspected_count": 0,
            "soft_404_note": "No controlled soft-404 evidence probe was requested.",
        }
    summary = soft_404_evidence.get("summary") or {}
    return {
        "status": soft_404_evidence.get("status"),
        "confirmed_count": summary.get("confirmed_count", 0),
        "suspected_count": summary.get("suspected_count", 0),
        "baseline_returned_success_status": summary.get("baseline_returned_success_status"),
        "soft_404_note": summary.get("note"),
    }


def _build_evidence_readiness_summary(evidence_completeness: dict[str, Any] | None) -> dict[str, Any]:
    clauses = [
        clause
        for clause in (evidence_completeness or {}).get("clauses", [])
        if isinstance(clause, dict)
    ]
    status_counts = Counter(str(clause.get("runtime_evidence_status", "unknown")) for clause in clauses)
    method_counts = Counter(str(clause.get("primary_method", "unknown")) for clause in clauses)
    domain_counts = Counter(str(clause.get("domain", "unknown")) for clause in clauses)
    incomplete_clauses = [
        {
            "clause_id": clause.get("clause_id"),
            "domain": clause.get("domain"),
            "title": clause.get("title"),
            "runtime_evidence_status": clause.get("runtime_evidence_status"),
            "runtime_evidence_completeness": clause.get("runtime_evidence_completeness"),
            "missing_channels": clause.get("missing_channels") or [],
            "primary_method": clause.get("primary_method"),
            "judgement_allowed": clause.get("judgement_allowed", False),
            "judgement_status": clause.get("judgement_status"),
            "judgement_reason": clause.get("judgement_reason"),
        }
        for clause in clauses
        if clause.get("runtime_evidence_status") in {"missing", "partial"}
        or not clause.get("judgement_allowed", False)
    ]
    incomplete_clauses.sort(
        key=lambda clause: (
            float(clause.get("runtime_evidence_completeness") or 0),
            str(clause.get("clause_id") or ""),
        )
    )
    return {
        "clause_count": len(clauses),
        "runtime_status_counts": dict(status_counts),
        "judgement_status_counts": dict(
            Counter(str(clause.get("judgement_status", "unknown")) for clause in clauses)
        ),
        "method_counts": dict(method_counts),
        "domain_counts": dict(domain_counts),
        "complete_count": status_counts.get("complete", 0),
        "partial_count": status_counts.get("partial", 0),
        "missing_count": status_counts.get("missing", 0),
        "judgeable_count": sum(1 for clause in clauses if clause.get("judgement_allowed")),
        "not_judgeable_count": sum(1 for clause in clauses if not clause.get("judgement_allowed")),
        "top_incomplete_clauses": incomplete_clauses[:15],
        "readiness_note": (
            "Channel readiness measures whether broad evidence channels were collected. "
            "Judgement eligibility additionally requires an implemented clause-specific "
            "checker or AI layer. Neither measure is itself a pass/fail result."
        ),
    }


def build_json_report(audit_result: dict[str, Any]) -> dict[str, Any]:
    acquisition_failure = audit_result.get("acquisition_failure")
    if acquisition_failure:
        score = score_finding_records([])
        return {
            "schema_version": REPORT_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "audit": {
                "audit_id": audit_result.get("audit_id"),
                "status": audit_result.get("status"),
                "url": audit_result.get("url"),
                "audit_mode": audit_result.get("audit_mode"),
                "audit_profile": audit_result.get("audit_profile"),
                "score": score,
                "url_policy": audit_result.get("url_policy"),
                "clause_catalog": audit_result.get("clause_catalog"),
            },
            "crawl": audit_result.get("crawl"),
            "acquisition_failure": acquisition_failure,
            "findings": [],
            "candidate_findings": [],
            "score": score,
            "summary": {
                "total_findings": 0,
                "candidate_finding_count": 0,
                "accepted_finding_count": 0,
                "rejected_finding_count": 0,
                "crawl": _build_crawl_summary(audit_result.get("crawl")),
                "acquisition_failure": acquisition_failure,
                "report_note": (
                    "The audit stopped before clause processing because no public HTML "
                    "page evidence was acquired. No compliance score is produced from "
                    "this run."
                ),
            },
        }

    findings = _attach_clause_grounding(list(audit_result.get("findings", [])))
    audit_validation = validate_audit_findings(findings)
    score = audit_result.get("score", {})
    crawl = audit_result.get("crawl")
    rendered_evidence = audit_result.get("rendered_evidence")
    rendered_pages = audit_result.get("rendered_pages")
    render_target_manifest = audit_result.get("render_target_manifest")
    vlm_screenshot_manifest = audit_result.get("vlm_screenshot_manifest")
    accessibility_analysis = audit_result.get("accessibility_analysis")
    accessibility_analyses = audit_result.get("accessibility_analyses")
    external_accessibility_analyses = audit_result.get("external_accessibility_analyses")
    browser_evidence = audit_result.get("browser_evidence")
    rendered_link_discovery = audit_result.get("rendered_link_discovery")
    rendered_route_crawl = audit_result.get("rendered_route_crawl")
    language_target_crawl = audit_result.get("language_target_crawl")
    soft_404_evidence = audit_result.get("soft_404_evidence")
    artifact_manifest = audit_result.get("artifact_manifest")
    document_fetch = audit_result.get("document_fetch")
    ocr_readiness = audit_result.get("ocr_readiness")
    rendered_document_inventory = audit_result.get("rendered_document_inventory")
    security_evidence = audit_result.get("security_evidence")
    link_check = audit_result.get("link_check")
    site_signals = audit_result.get("site_signals")
    scanner_input_scope = audit_result.get("scanner_input_scope")
    multilingual_pair_manifest = audit_result.get("multilingual_pair_manifest")
    document_evidence_plan = audit_result.get("document_evidence_plan") or build_document_evidence_plan(site_signals)
    if rendered_evidence and not accessibility_analysis:
        accessibility_analysis = analyze_rendered_accessibility(rendered_evidence)
    if rendered_pages and not accessibility_analyses:
        accessibility_analyses = [
            analyze_rendered_accessibility(page)
            for page in rendered_pages
            if isinstance(page, dict)
        ]
    if rendered_pages and not external_accessibility_analyses:
        external_accessibility_analyses = [
            page["external_accessibility_analysis"]
            for page in rendered_pages
            if isinstance(page, dict) and page.get("external_accessibility_analysis")
        ]
    if rendered_pages and not browser_evidence:
        browser_evidence = build_clause_targeted_browser_evidence(rendered_pages)
    evidence_graph = audit_result.get("evidence_graph") or build_evidence_graph(
        crawl,
        findings,
        rendered_evidence,
        accessibility_analysis,
        document_evidence_plan,
        document_fetch=document_fetch,
        link_check=link_check,
        browser_evidence=browser_evidence,
        artifact_manifest=artifact_manifest,
        security_evidence=security_evidence,
        rendered_pages=rendered_pages,
        accessibility_analyses=accessibility_analyses,
        external_accessibility_analyses=external_accessibility_analyses,
        rendered_link_discovery=rendered_link_discovery,
        rendered_route_crawl=rendered_route_crawl,
        language_target_crawl=language_target_crawl,
        soft_404_evidence=soft_404_evidence,
        site_signals=site_signals,
        multilingual_pair_manifest=multilingual_pair_manifest,
        audit_url=audit_result.get("url"),
    )
    evidence_graph_validation = validate_evidence_graph(evidence_graph)
    evidence_completeness = audit_result.get("evidence_completeness") or assess_evidence_completeness(
        {**audit_result, "findings": findings},
        evidence_graph,
    ).to_dict()
    execution_plan = audit_result.get("execution_plan") or build_audit_execution_plan(
        {**audit_result, "findings": findings},
        evidence_graph,
    ).to_dict()
    execution_plan_validation = audit_result.get(
        "execution_plan_validation"
    ) or validate_execution_plan(execution_plan, evidence_graph).to_dict()
    ai_task_plan = audit_result.get("ai_task_plan") or build_ai_audit_tasks(
        {**audit_result, "findings": findings},
        execution_plan,
        evidence_graph,
    ).to_dict()
    ai_task_readiness = audit_result.get(
        "ai_task_readiness"
    ) or build_ai_task_readiness_matrix(ai_task_plan)
    benchmark_readiness = audit_result.get(
        "benchmark_ai_layer_readiness"
    ) or load_configured_ai_layer_readiness()
    ai_execution = audit_result.get("ai_execution") or {
        **run_ai_task_plan(ai_task_plan, benchmark_readiness=benchmark_readiness),
        "execution_note": "No model adapter was attached to this report build; default fail-closed abstention policy was used.",
    }
    ai_layer_readiness = audit_result.get("ai_layer_readiness") or build_runtime_ai_layer_status(
        ai_task_plan,
        ai_execution,
        benchmark_readiness=benchmark_readiness,
    )
    ai_model_deployment = audit_result.get("ai_model_deployment") or build_ai_model_deployment_status(
        benchmark_readiness=benchmark_readiness,
    )
    ai_scoring_gate = audit_result.get("ai_scoring_gate") or gate_ai_findings_for_scoring(
        ai_execution,
        ai_layer_readiness,
    )
    ai_scoring_gate_validation = audit_result.get(
        "ai_scoring_gate_validation"
    ) or validate_ai_scoring_gate(
        ai_execution,
        ai_layer_readiness,
        ai_scoring_gate,
    ).to_dict()
    ai_review_observations = audit_result.get(
        "ai_review_observations"
    ) or build_ai_review_observations(
        ai_execution,
        ai_scoring_gate,
        ai_layer_readiness,
    )
    ai_finding_merge = audit_result.get("ai_finding_merge")
    accessibility_clause_coverage = audit_result.get(
        "accessibility_clause_coverage"
    ) or build_accessibility_clause_coverage(external_accessibility_analyses)
    engine_decision_validation = audit_result.get(
        "engine_decision_validation"
    ) or validate_findings_against_execution_plan(findings, execution_plan).to_dict()
    engine_assessment = audit_result.get("engine_assessment") or build_engine_assessment(
        findings,
        execution_plan,
    )
    accepted_findings = _attach_clause_grounding(
        list(engine_assessment.get("accepted_findings") or [])
    )
    engine_assessment = {
        **engine_assessment,
        "accepted_findings": accepted_findings,
    }
    audit_engine_ledger = audit_result.get("audit_engine_ledger") or build_audit_engine_ledger(
        execution_plan,
        audit_result.get("clause_execution"),
        engine_assessment,
        ai_task_plan,
        ai_execution,
    )
    engine_coverage_matrix = audit_result.get(
        "engine_coverage_matrix"
    ) or build_engine_coverage_matrix(
        execution_plan,
        clause_execution=audit_result.get("clause_execution"),
        engine_assessment=engine_assessment,
        ai_task_plan=ai_task_plan,
        ai_execution=ai_execution,
    )
    official_clause_mapping = audit_result.get(
        "official_clause_mapping"
    ) or build_official_clause_mapping(
        execution_plan,
        evidence_graph=evidence_graph,
        clause_execution=audit_result.get("clause_execution"),
        engine_assessment=engine_assessment,
        ai_task_plan=ai_task_plan,
        ai_execution=ai_execution,
    )
    clause_executor_registry = validate_clause_executor_registry().to_dict()
    clause_execution = audit_result.get("clause_execution") or {
        "schema_version": "1.0",
        "seed_finding_count": len(findings),
        "executed_layers": [],
        "skipped_layers": [],
        "final_finding_count": len(findings),
        "execution_note": "No concrete clause execution trace was attached to this report.",
    }
    score = score_finding_records(accepted_findings)
    official_88_clause_audit = audit_result.get(
        "official_88_clause_audit"
    ) or build_official_88_clause_audit_summary(
        audit_engine_ledger,
        score,
    )
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "audit": {
            "audit_id": audit_result.get("audit_id"),
            "status": audit_result.get("status"),
            "url": audit_result.get("url"),
            "audit_mode": audit_result.get("audit_mode"),
            "audit_profile": audit_result.get("audit_profile"),
            "score": score,
            "url_policy": audit_result.get("url_policy"),
            "clause_catalog": audit_result.get("clause_catalog"),
        },
        "crawl": crawl,
        "document_evidence_plan": document_evidence_plan,
        "rendered_document_inventory": rendered_document_inventory,
        "document_fetch": document_fetch,
        "ocr_readiness": ocr_readiness,
        "security_evidence": security_evidence,
        "link_check": link_check,
        "scanner_input_scope": scanner_input_scope,
        "multilingual_pair_manifest": multilingual_pair_manifest,
        "browser_evidence": browser_evidence,
        "rendered_link_discovery": rendered_link_discovery,
        "rendered_route_crawl": rendered_route_crawl,
        "language_target_crawl": language_target_crawl,
        "soft_404_evidence": soft_404_evidence,
        "rendered_evidence": rendered_evidence,
        "rendered_pages": rendered_pages,
        "render_target_manifest": render_target_manifest,
        "vlm_screenshot_manifest": vlm_screenshot_manifest,
        "accessibility_analysis": accessibility_analysis,
        "accessibility_analyses": accessibility_analyses,
        "external_accessibility_analyses": external_accessibility_analyses,
        "accessibility_clause_coverage": accessibility_clause_coverage,
        "artifacts": artifact_manifest,
        "evidence_graph": evidence_graph,
        "evidence_completeness": evidence_completeness,
        "execution_plan": execution_plan,
        "execution_plan_validation": execution_plan_validation,
        "ai_task_plan": ai_task_plan,
        "ai_task_readiness": ai_task_readiness,
        "ai_execution": ai_execution,
        "ai_layer_readiness": ai_layer_readiness,
        "ai_model_deployment": ai_model_deployment,
        "ai_scoring_gate": ai_scoring_gate,
        "ai_scoring_gate_validation": ai_scoring_gate_validation,
        "ai_review_observations": ai_review_observations,
        "ai_finding_merge": ai_finding_merge,
        "engine_decision_validation": engine_decision_validation,
        "engine_assessment": engine_assessment,
        "audit_engine_ledger": audit_engine_ledger,
        "official_88_clause_audit": official_88_clause_audit,
        "engine_coverage_matrix": engine_coverage_matrix,
        "official_clause_mapping": official_clause_mapping,
        "clause_execution": clause_execution,
        "clause_executor_registry": clause_executor_registry,
        "audit_validation": audit_validation.to_dict(),
        "evidence_graph_validation": evidence_graph_validation.to_dict(),
        "summary": {
            "total_findings": len(accepted_findings),
            "candidate_finding_count": len(findings),
            "accepted_finding_count": len(accepted_findings),
            "rejected_finding_count": len(engine_assessment.get("rejected_findings") or []),
            "audit_validation": audit_validation.to_dict(),
            "coverage": _build_coverage_summary(accepted_findings),
            "candidate_coverage": _build_coverage_summary(findings),
            "confidence": _build_confidence_summary(accepted_findings, crawl),
            "crawl": _build_crawl_summary(crawl),
            "language_target_crawl": _build_crawl_summary(language_target_crawl),
            "rendered_evidence": _build_render_summary(rendered_evidence),
            "rendered_pages": _build_rendered_pages_summary(rendered_pages),
            "visual_inputs": _build_visual_input_summary(
                render_target_manifest,
                vlm_screenshot_manifest,
            ),
            "accessibility_analysis": _build_accessibility_summary(accessibility_analysis),
            "external_accessibility": _build_external_accessibility_summary(external_accessibility_analyses),
            "accessibility_clause_coverage": {
                "accessibility_clause_count": accessibility_clause_coverage.get(
                    "accessibility_clause_count", 0
                ),
                "axe_related_clause_count": accessibility_clause_coverage.get(
                    "axe_related_clause_count", 0
                ),
                "engine_executable_clause_count": accessibility_clause_coverage.get(
                    "engine_executable_clause_count", 0
                ),
                "not_currently_executed_clause_count": accessibility_clause_coverage.get(
                    "not_currently_executed_clause_count", 0
                ),
                "coverage_status_counts": accessibility_clause_coverage.get(
                    "coverage_status_counts", {}
                ),
                "full_accessibility_claim": accessibility_clause_coverage.get(
                    "full_accessibility_claim", False
                ),
                "coverage_note": accessibility_clause_coverage.get("coverage_note"),
            },
            "documents": _build_document_summary(document_evidence_plan, document_fetch, ocr_readiness),
            "artifacts": _build_artifact_summary(artifact_manifest),
            "security": _build_security_summary(security_evidence),
            "links": _build_link_check_summary(link_check),
            "scanner_input_scope": scanner_input_scope or {
                "acquisition_pass_count": 1,
                "includes_supplemental_rendered_routes": False,
            },
            "browser_evidence": _build_browser_evidence_summary(browser_evidence),
            "multilingual_pairs": _build_multilingual_pair_summary(multilingual_pair_manifest),
            "rendered_link_discovery": _build_rendered_link_discovery_summary(rendered_link_discovery),
            "soft_404": _build_soft_404_summary(soft_404_evidence),
            "evidence_graph": evidence_graph.get("summary", {}),
            "evidence_completeness": evidence_completeness.get("summary", {}),
            "evidence_readiness": _build_evidence_readiness_summary(evidence_completeness),
            "execution_plan": execution_plan.get("summary", {}),
            "execution_plan_validation": execution_plan_validation,
            "ai_task_plan": {
                "task_count": ai_task_plan.get("task_count", 0),
                "ready_task_count": ai_task_plan.get("ready_task_count", 0),
                "blocked_task_count": ai_task_plan.get("blocked_task_count", 0),
                **(ai_task_plan.get("summary") or {}),
            },
            "ai_task_readiness": ai_task_readiness.get("summary", {}),
            "ai_execution": ai_execution.get("summary", {}),
            "ai_layer_readiness": ai_layer_readiness.get("summary", {}),
            "ai_model_deployment": ai_model_deployment.get("summary", {}),
            "ai_scoring_gate": (ai_scoring_gate or {}).get("summary", {}),
            "ai_scoring_gate_validation": ai_scoring_gate_validation,
            "ai_review_observations": ai_review_observations.get("summary", {}),
            "ai_finding_merge": ai_finding_merge or {},
            "engine_decision_validation": engine_decision_validation,
            "engine_assessment": engine_assessment.get("summary", {}),
            "audit_engine_ledger": audit_engine_ledger.get("summary", {}),
            "official_88_clause_audit": {
                key: value
                for key, value in official_88_clause_audit.items()
                if key != "clause_rows"
            },
            "engine_coverage_matrix": engine_coverage_matrix.get("summary", {}),
            "official_clause_mapping": official_clause_mapping.get("summary", {}),
            "clause_execution": {
                "seed_finding_count": clause_execution.get("seed_finding_count", 0),
                "executed_layer_count": len(clause_execution.get("executed_layers") or []),
                "skipped_layer_count": len(clause_execution.get("skipped_layers") or []),
                "final_finding_count": clause_execution.get("final_finding_count", 0),
                "executed_layers": clause_execution.get("executed_layers") or [],
                "skipped_layers": clause_execution.get("skipped_layers") or [],
            },
            "clause_executor_registry": clause_executor_registry.get("summary", {}),
            "evidence_graph_validation": evidence_graph_validation.to_dict(),
            "by_domain": _count_by(accepted_findings, "domain"),
            "by_status": _count_by(accepted_findings, "status"),
            "by_severity": _count_by(accepted_findings, "severity"),
            "by_official_importance": _count_by(accepted_findings, "official_importance"),
            "by_observed_risk": _count_by(accepted_findings, "observed_risk_level"),
            "candidate_by_status": _count_by(findings, "status"),
            "severity_note": (
                "The severity field represents official clause importance. "
                "Observed risk is derived separately from evidence status."
            ),
            "manual_review_required": [
                finding
                for finding in accepted_findings
                if finding.get("status") == "manual"
                or finding.get("manual_review_reason")
            ],
            "critical_failures": [
                finding
                for finding in accepted_findings
                if finding.get("status") == "fail"
                and finding.get("severity") == "critical"
            ],
            "critical_importance_pending_review": [
                finding
                for finding in accepted_findings
                if finding.get("status") in {"manual", "partial"}
                and finding.get("severity") == "critical"
            ],
        },
        "candidate_findings_by_domain": _group_findings_by_domain(findings),
        "candidate_findings": findings,
        "findings_by_domain": _group_findings_by_domain(accepted_findings),
        "findings": accepted_findings,
    }
