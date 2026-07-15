from __future__ import annotations

from dataclasses import dataclass, field
from collections import defaultdict
from typing import Any

from app.core.enums import AuditStatus, AutomationLevel, CheckMethod, Domain, Severity
from app.knowledge.clauses_loader import get_clause_catalog


REQUIRED_FINDING_FIELDS = (
    "clause_id",
    "domain",
    "title",
    "status",
    "severity",
    "evidence",
    "fix",
    "automation_level",
    "method",
    "confidence",
    "reference",
)


@dataclass(frozen=True)
class AuditValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    finding_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "finding_count": self.finding_count,
        }


def _enum_values(enum_type: type) -> set[str]:
    return {item.value for item in enum_type}


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _missing_fields(record: dict[str, Any]) -> list[str]:
    return [field_name for field_name in REQUIRED_FINDING_FIELDS if field_name not in record]


def validate_audit_findings(findings: list[dict[str, Any]] | None) -> AuditValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    catalog = get_clause_catalog()

    if not isinstance(findings, list):
        return AuditValidationResult(
            valid=False,
            errors=["findings must be a list."],
        )

    status_values = _enum_values(AuditStatus)
    severity_values = _enum_values(Severity)
    domain_values = _enum_values(Domain)
    automation_values = _enum_values(AutomationLevel)
    method_values = _enum_values(CheckMethod)
    findings_by_clause: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)

    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(f"findings[{index}] must be a dictionary.")
            continue

        missing = _missing_fields(finding)
        if missing:
            errors.append(f"findings[{index}] missing fields: {', '.join(missing)}.")

        clause_id = str(finding.get("clause_id") or "")
        findings_by_clause[clause_id].append((index, finding))
        clause = catalog.get(clause_id)
        if not clause:
            errors.append(f"findings[{index}] references unknown clause_id '{clause_id}'.")

        domain = str(finding.get("domain") or "")
        if domain not in domain_values:
            errors.append(f"findings[{index}] has invalid domain '{domain}'.")
        elif clause and domain != clause.domain.value:
            errors.append(
                f"findings[{index}] domain '{domain}' does not match catalog domain "
                f"'{clause.domain.value}' for {clause_id}."
            )

        severity = str(finding.get("severity") or "")
        if severity not in severity_values:
            errors.append(f"findings[{index}] has invalid severity '{severity}'.")
        elif clause and severity != clause.severity.value:
            warnings.append(
                f"findings[{index}] severity '{severity}' differs from catalog severity "
                f"'{clause.severity.value}' for {clause_id}."
            )

        status = str(finding.get("status") or "")
        if status not in status_values:
            errors.append(f"findings[{index}] has invalid status '{status}'.")

        automation_level = str(finding.get("automation_level") or "")
        if automation_level not in automation_values:
            errors.append(f"findings[{index}] has invalid automation_level '{automation_level}'.")

        method = str(finding.get("method") or "")
        if method not in method_values:
            errors.append(f"findings[{index}] has invalid method '{method}'.")

        confidence = finding.get("confidence")
        if not _is_number(confidence) or not 0 <= float(confidence) <= 1:
            errors.append(f"findings[{index}] confidence must be between 0 and 1.")

        if not str(finding.get("title") or "").strip():
            errors.append(f"findings[{index}] title must not be empty.")
        if not str(finding.get("evidence") or "").strip():
            errors.append(f"findings[{index}] evidence must not be empty.")
        if not str(finding.get("fix") or "").strip():
            errors.append(f"findings[{index}] fix must not be empty.")
        if not str(finding.get("reference") or "").strip():
            errors.append(f"findings[{index}] reference must not be empty.")

        evidence_locations = finding.get("evidence_locations")
        if evidence_locations is None:
            warnings.append(f"findings[{index}] has no evidence_locations.")
        elif not isinstance(evidence_locations, list):
            errors.append(f"findings[{index}].evidence_locations must be a list.")

        if status == AuditStatus.MANUAL.value and not finding.get("manual_review_reason"):
            warnings.append(f"findings[{index}] is manual but has no manual_review_reason.")
        if status == AuditStatus.FAIL.value and finding.get("manual_review_reason"):
            warnings.append(f"findings[{index}] is a fail but also has manual_review_reason.")

    for clause_id, grouped in findings_by_clause.items():
        if not clause_id or len(grouped) < 2:
            continue
        sub_check_ids = [str(finding.get("sub_check_id") or "") for _, finding in grouped]
        if any(not sub_check_id for sub_check_id in sub_check_ids):
            indexes = ", ".join(str(index) for index, _ in grouped)
            errors.append(
                f"Clause {clause_id} has multiple final findings at indexes {indexes} without "
                "distinct named sub-checks."
            )
        elif len(set(sub_check_ids)) != len(sub_check_ids):
            errors.append(f"Clause {clause_id} has duplicate sub_check_id values.")

    return AuditValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        finding_count=len(findings),
    )


def validate_audit_result(audit_result: dict[str, Any] | None) -> AuditValidationResult:
    if not isinstance(audit_result, dict):
        return AuditValidationResult(valid=False, errors=["audit_result must be a dictionary."])
    return validate_audit_findings(audit_result.get("findings", []))
