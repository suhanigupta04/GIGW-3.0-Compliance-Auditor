from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol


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

    automatable_total = sum(1 for finding in finding_list if finding.automatable)
    automatable_passed = sum(
        1
        for finding in finding_list
        if finding.automatable and finding.status == "pass"
    )

    scored_total = total - manual - not_applicable - not_checked - errors
    compliance_score = round((passed / scored_total) * 100) if scored_total > 0 else 0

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
        "automatable_checks": automatable_total,
        "automatable_passed": automatable_passed,
        "compliance_score": compliance_score,
        "rating": (
            "High Risk"
            if critical_fails > 0
            else "Needs Improvement"
            if compliance_score < 60
            else "Partially Compliant"
            if compliance_score < 80
            else "Largely Compliant"
        ),
    }

