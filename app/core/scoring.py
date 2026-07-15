from __future__ import annotations

from collections.abc import Iterable
from types import SimpleNamespace
from typing import Protocol

from app.knowledge.clauses_loader import get_clause_catalog


class FindingLike(Protocol):
    status: str
    severity: str
    automatable: bool


def score_findings(findings: Iterable[FindingLike]) -> dict:
    finding_list = list(findings)
    total = len(finding_list)
    passed = sum(1 for finding in finding_list if finding.status == "pass")
    failed = sum(1 for finding in finding_list if finding.status == "fail")
    partial = sum(1 for finding in finding_list if finding.status == "partial")
    manual = sum(1 for finding in finding_list if finding.status == "manual")
    not_applicable = sum(1 for finding in finding_list if finding.status == "not_applicable")
    not_checked = sum(1 for finding in finding_list if finding.status == "not_checked")
    errors = sum(1 for finding in finding_list if finding.status == "error")

    critical_fails = sum(
        1
        for finding in finding_list
        if finding.status == "fail" and finding.severity == "critical"
    )
    critical_pending_review = sum(
        1
        for finding in finding_list
        if finding.status in {"manual", "partial"} and finding.severity == "critical"
    )

    automatable_total = sum(1 for finding in finding_list if finding.automatable)
    automatable_passed = sum(
        1
        for finding in finding_list
        if finding.automatable and finding.status == "pass"
    )

    scored_total = passed + failed
    observed_scored_checks_score = round((passed / scored_total) * 100) if scored_total > 0 else None
    evidence_limited_count = partial + manual + not_checked + errors
    evidence_coverage_percent = round((scored_total / total) * 100) if total > 0 else 0
    judged_clause_ids = {
        str(clause_id)
        for finding in finding_list
        if finding.status in {"pass", "fail", "not_applicable"}
        and (clause_id := getattr(finding, "clause_id", None))
    }
    catalog_clause_count = len(get_clause_catalog().all())
    catalog_judgement_coverage_percent = round(
        (len(judged_clause_ids) / catalog_clause_count) * 100,
        2,
    ) if judged_clause_ids and catalog_clause_count else 0.0
    final_gigw_score_publishable = (
        catalog_clause_count > 0 and len(judged_clause_ids) == catalog_clause_count
    )
    tested_compliance_score = observed_scored_checks_score
    final_gigw_score = tested_compliance_score if final_gigw_score_publishable else None

    if total == 0:
        rating = "No Checks Run"
    elif critical_fails > 0:
        rating = "Critical Issues Observed"
    elif tested_compliance_score is None:
        rating = "No Scored Checks"
    elif tested_compliance_score < 60:
        rating = "Needs Improvement"
    elif tested_compliance_score < 80:
        rating = "Partially Compliant"
    else:
        rating = "Largely Compliant"

    return {
        "total_checks": total,
        "scored_checks": scored_total,
        "passed": passed,
        "failed": failed,
        "partial": partial,
        "manual_review_required": manual,
        "not_applicable": not_applicable,
        "not_checked": not_checked,
        "errors": errors,
        "critical_failures": critical_fails,
        "critical_importance_pending_review": critical_pending_review,
        "evidence_limited_checks": evidence_limited_count,
        "evidence_coverage_percent": evidence_coverage_percent,
        "catalog_clause_count": catalog_clause_count,
        "catalog_judged_clause_count": len(judged_clause_ids),
        "catalog_judgement_coverage_percent": catalog_judgement_coverage_percent,
        "automatable_checks": automatable_total,
        "automatable_passed": automatable_passed,
        "tested_compliance_score": tested_compliance_score,
        "tested_score_denominator": scored_total,
        "tested_score_numerator": passed,
        "observed_scored_checks_score": observed_scored_checks_score,
        "compliance_score": tested_compliance_score,
        "final_gigw_score": final_gigw_score,
        "final_gigw_score_publishable": final_gigw_score_publishable,
        "compliance_score_publishable": final_gigw_score_publishable,
        "rating": rating,
        "rating_note": (
            "The detailed score object records accepted pass/fail findings from the engine. "
            "This internal finding-level score is not a full GIGW compliance determination. "
            "The dashboard and HTML report use the official 88-clause public audit summary "
            "so that public-site, backend-only, and not-applicable clauses are accounted for consistently."
        ),
    }


def score_finding_records(findings: Iterable[dict]) -> dict:
    return score_findings(
        SimpleNamespace(
            status=str(finding.get("status") or "not_checked"),
            severity=str(finding.get("severity") or "major"),
            automatable=bool(finding.get("automatable")),
            clause_id=finding.get("clause_id"),
        )
        for finding in findings
    )
