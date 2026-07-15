from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from app.core.enums import Domain
from app.engine.executor_registry import build_clause_executor_registry
from app.knowledge.clauses_loader import get_clause_catalog


WCAG_REFERENCE_PATTERN = re.compile(r"(?<!\d)([1-4]\.\d\.\d)(?!\d)")
ACCESSIBILITY_ENGINE_SOURCE = "accessibility_engine"


def _wcag_references(value: str | None) -> list[str]:
    return sorted(set(WCAG_REFERENCE_PATTERN.findall(value or "")))


def _axe_rule_records_by_clause(
    analyses: list[dict[str, Any]] | None,
) -> dict[str, list[dict[str, Any]]]:
    records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for analysis in analyses or []:
        if not isinstance(analysis, dict):
            continue
        page_url = analysis.get("page_url")
        for rule in analysis.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            for clause_id in rule.get("related_gigw_clauses") or []:
                records[str(clause_id)].append(
                    {
                        "page_url": page_url or rule.get("page_url"),
                        "rule_id": rule.get("rule_id"),
                        "status": rule.get("status"),
                        "impact": rule.get("impact"),
                        "wcag_success_criteria": rule.get("wcag_success_criteria") or [],
                        "node_count": len(rule.get("nodes") or []),
                    }
                )
    return records


def _executors_by_accessibility_clause() -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for registration in build_clause_executor_registry():
        for clause_id in registration.clause_ids:
            clause = get_clause_catalog().get(clause_id)
            if clause is None or clause.domain != Domain.ACCESSIBILITY:
                continue
            grouped[clause_id].append(registration.to_dict())
    return grouped


def _axe_clause_status(rule_records: list[dict[str, Any]]) -> str:
    statuses = {str(record.get("status") or "") for record in rule_records}
    if "violation" in statuses:
        return "violation_evidence"
    if "incomplete" in statuses:
        return "incomplete_evidence"
    if "pass" in statuses:
        return "pass_supporting_evidence"
    if "inapplicable" in statuses:
        return "inapplicable_in_sample"
    return "not_tested_by_axe"


def build_accessibility_clause_coverage(
    external_accessibility_analyses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Describe current accessibility checking coverage across all GIGW A-clauses.

    This is coverage accounting, not compliance scoring. It separates axe/WCAG
    evidence, deterministic/browser executors, and remaining implementation gaps.
    """

    catalog = get_clause_catalog()
    clauses = catalog.by_domain(Domain.ACCESSIBILITY)
    rule_records_by_clause = _axe_rule_records_by_clause(external_accessibility_analyses)
    executors_by_clause = _executors_by_accessibility_clause()
    clause_records: list[dict[str, Any]] = []
    status_counts: Counter[str] = Counter()
    executor_source_counts: Counter[str] = Counter()

    for clause in clauses:
        rule_records = rule_records_by_clause.get(clause.clause_id, [])
        executors = executors_by_clause.get(clause.clause_id, [])
        executor_ids = sorted(str(executor.get("executor_id")) for executor in executors)
        executor_sources = sorted({str(executor.get("source_layer")) for executor in executors})
        for source in executor_sources:
            executor_source_counts[source] += 1
        axe_status = _axe_clause_status(rule_records)
        if rule_records and executors:
            coverage_status = "axe_and_engine_executor"
        elif rule_records:
            coverage_status = "axe_evidence_only"
        elif executors:
            coverage_status = "engine_executor_no_current_axe_evidence"
        else:
            coverage_status = "not_currently_executed"
        status_counts[coverage_status] += 1

        clause_records.append(
            {
                "clause_id": clause.clause_id,
                "title": clause.title,
                "wcag_reference": clause.wcag_reference,
                "wcag_success_criteria": _wcag_references(clause.wcag_reference),
                "axe_status": axe_status,
                "axe_rule_count": len(rule_records),
                "axe_violation_rule_count": sum(
                    1 for record in rule_records if record.get("status") == "violation"
                ),
                "axe_incomplete_rule_count": sum(
                    1 for record in rule_records if record.get("status") == "incomplete"
                ),
                "axe_pass_rule_count": sum(1 for record in rule_records if record.get("status") == "pass"),
                "axe_page_count": len(
                    {str(record.get("page_url")) for record in rule_records if record.get("page_url")}
                ),
                "axe_node_count": sum(int(record.get("node_count") or 0) for record in rule_records),
                "executor_ids": executor_ids,
                "executor_sources": executor_sources,
                "coverage_status": coverage_status,
                "final_pass_claim_allowed": any(
                    bool(executor.get("can_emit_final_pass")) for executor in executors
                ),
                "coverage_note": (
                    "axe-core provides supporting WCAG evidence; final GIGW judgement still depends "
                    "on clause-specific executor policy, page scope, and cited evidence."
                    if rule_records
                    else "No axe-core evidence for this clause was observed in the current rendered sample."
                ),
            }
        )

    return {
        "schema_version": "1.0",
        "accessibility_clause_count": len(clauses),
        "coverage_status_counts": dict(status_counts),
        "executor_source_counts": dict(executor_source_counts),
        "axe_related_clause_count": len(rule_records_by_clause),
        "engine_executable_clause_count": len(executors_by_clause),
        "not_currently_executed_clause_count": status_counts.get("not_currently_executed", 0),
        "full_accessibility_claim": False,
        "coverage_note": (
            "This is an accessibility engine coverage map across all official GIGW accessibility "
            "clauses. It must not be read as a full accessibility compliance certificate."
        ),
        "clauses": clause_records,
    }
