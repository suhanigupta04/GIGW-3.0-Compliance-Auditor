from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


AXE_DIRECT_PASS_CLAUSES = {
    "A07",
    "A08",
    "A11",
    "A14",
    "A18",
    "A36",
}


def _confidence_ceiling_by_clause() -> dict[str, float]:
    ceilings: dict[str, float] = {}
    for entry in (load_automation_matrix().get("entries") or []):
        if not isinstance(entry, dict):
            continue
        clause_id = entry.get("clause_id")
        ceiling = entry.get("confidence_ceiling")
        if isinstance(clause_id, str) and isinstance(ceiling, int | float) and not isinstance(ceiling, bool):
            bounded_ceiling = float(ceiling)
            if entry.get("implementation_status") == "partially_implemented":
                bounded_ceiling = min(bounded_ceiling, 0.8)
            ceilings[clause_id] = bounded_ceiling
    return ceilings


def _bounded_confidence(clause_id: str, proposed: float) -> float:
    ceiling = _confidence_ceiling_by_clause().get(clause_id)
    if ceiling is None:
        return proposed
    return min(proposed, ceiling)


def _rules_by_clause(
    analyses: list[dict[str, Any]] | None,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for analysis in analyses or []:
        if not isinstance(analysis, dict):
            continue
        for rule in analysis.get("rules") or []:
            if not isinstance(rule, dict) or rule.get("status") not in {"violation", "incomplete", "pass"}:
                continue
            for clause_id in rule.get("related_gigw_clauses") or []:
                grouped[str(clause_id)].append(rule)
    return grouped


def _rule_locations(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    locations: list[dict[str, Any]] = []
    for rule in rules:
        nodes = list(rule.get("nodes") or [])
        if not nodes:
            locations.append(
                {
                    "page_url": rule.get("page_url"),
                    "evidence_type": "external_accessibility_rule",
                    "signal": rule.get("rule_id"),
                    "value": rule.get("status"),
                    "source": rule.get("engine") or "axe-core",
                    "metadata": {
                        "impact": rule.get("impact"),
                        "wcag_success_criteria": rule.get("wcag_success_criteria") or [],
                        "help_url": rule.get("help_url"),
                    },
                }
            )
            continue
        for node in nodes:
            locations.append(
                {
                    "page_url": rule.get("page_url"),
                    "selector": (node.get("target") or [None])[0],
                    "evidence_type": "external_accessibility_rule",
                    "signal": rule.get("rule_id"),
                    "value": rule.get("status"),
                    "source": rule.get("engine") or "axe-core",
                    "metadata": {
                        "impact": rule.get("impact"),
                        "failure_summary": node.get("failure_summary"),
                        "wcag_success_criteria": rule.get("wcag_success_criteria") or [],
                        "help_url": rule.get("help_url"),
                    },
                }
            )
    return locations


def run_accessibility_engine_checks(
    analyses: list[dict[str, Any]] | None,
) -> list[Finding]:
    """Convert conclusive and incomplete axe evidence into conservative GIGW findings.

    Axe pass evidence is converted only for directly axe-testable clauses where
    the execution planner also permits a scoped final pass for the current run.
    """

    findings: list[Finding] = []
    for clause_id, rules in sorted(_rules_by_clause(analyses).items()):
        clause = get_clause_catalog().get(clause_id)
        if clause is None:
            continue
        violations = [rule for rule in rules if rule.get("status") == "violation"]
        incomplete = [rule for rule in rules if rule.get("status") == "incomplete"]
        page_urls = sorted({str(rule.get("page_url")) for rule in rules if rule.get("page_url")})
        rule_ids = sorted({str(rule.get("rule_id")) for rule in rules if rule.get("rule_id")})
        node_count = sum(len(rule.get("nodes") or []) for rule in rules)

        if violations:
            status = "fail"
            confidence = _bounded_confidence(clause_id, 0.95)
            manual_review_reason = None
            evidence = (
                f"axe-core reported {len(violations)} WCAG-mapped violation rule(s) "
                f"across {len(page_urls)} rendered page(s), affecting {node_count} retained node(s). "
                f"Rules: {', '.join(rule_ids)}."
            )
            fix = (
                "Correct the reported axe-core violations at the cited page URLs and selectors, "
                "then rerun the complete audit."
            )
        elif incomplete:
            status = "partial"
            confidence = 0.65
            manual_review_reason = (
                "axe-core marked these checks incomplete, so a conclusive pass or failure "
                "requires inspection of the cited nodes."
            )
            evidence = (
                f"axe-core returned {len(incomplete)} incomplete WCAG-mapped rule(s) "
                f"across {len(page_urls)} rendered page(s). Rules: {', '.join(rule_ids)}."
            )
            fix = "Review the cited incomplete axe-core checks and correct any confirmed accessibility barriers."
        elif clause_id in AXE_DIRECT_PASS_CLAUSES:
            status = "pass"
            confidence = _bounded_confidence(clause_id, 0.78)
            manual_review_reason = None
            evidence = (
                f"axe-core reported {len(rules)} mapped pass rule(s) "
                f"across {len(page_urls)} rendered page(s), with no mapped violations or incomplete "
                f"results for this directly axe-testable clause. Rules: {', '.join(rule_ids)}."
            )
            fix = "Continue validating this clause across the same rendered-page scope in future audits."
        else:
            continue

        findings.append(
            Finding(
                clause_id=clause_id,
                domain=clause.domain.value,
                title=clause.title,
                status=status,
                severity=clause.severity.value,
                evidence=evidence,
                fix=fix,
                automatable=True,
                reference=clause.gigw_reference,
                method="accessibility_engine",
                automation_level="external_tool",
                confidence=confidence,
                manual_review_reason=manual_review_reason,
                evidence_locations=_rule_locations(rules),
                metadata={
                    "engine": "axe-core",
                    "violation_rule_count": len(violations),
                    "incomplete_rule_count": len(incomplete),
                    "pass_rule_count": len(
                        [rule for rule in rules if rule.get("status") == "pass"]
                    ),
                    "retained_node_count": node_count,
                    "page_count": len(page_urls),
                    "rule_ids": rule_ids,
                    "pass_policy": (
                        "axe passes create scoped clause passes only for directly axe-testable "
                        "clauses approved by the execution planner"
                    ),
                },
            )
        )
    return findings


def merge_accessibility_engine_findings(
    existing_findings: list[dict[str, Any]],
    engine_findings: list[Finding],
    *,
    audit_mode: str | None = None,
) -> list[dict[str, Any]]:
    engine_by_clause = {finding.clause_id: finding for finding in engine_findings}
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()

    for existing in existing_findings:
        clause_id = str(existing.get("clause_id") or "")
        engine_finding = engine_by_clause.get(clause_id)
        if engine_finding is None:
            merged.append(existing)
            continue
        seen.add(clause_id)
        if engine_finding.status == "partial" and existing.get("status") == "fail":
            merged.append(existing)
            continue
        if audit_mode:
            engine_finding.audit_mode = audit_mode
        merged.append(engine_finding.to_dict())

    for clause_id, engine_finding in engine_by_clause.items():
        if clause_id in seen:
            continue
        if audit_mode:
            engine_finding.audit_mode = audit_mode
        merged.append(engine_finding.to_dict())
    return merged
