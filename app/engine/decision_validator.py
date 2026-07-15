from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.knowledge.clauses_loader import get_clause_catalog


FINAL_STATUSES = {"pass", "fail", "not_applicable"}
BOUNDED_STATUSES = {"partial"}
NON_JUDGEMENT_STATUSES = {"manual", "not_checked", "error"}


def _cited_evidence_ids(finding: dict[str, Any]) -> set[str]:
    cited: set[str] = set()
    for location in finding.get("evidence_locations") or []:
        if not isinstance(location, dict):
            continue
        evidence_id = location.get("evidence_id")
        if evidence_id:
            cited.add(str(evidence_id))
    for item in finding.get("evidence_items") or []:
        if not isinstance(item, dict):
            continue
        evidence_id = item.get("evidence_id")
        if evidence_id:
            cited.add(str(evidence_id))
    return cited


@dataclass(frozen=True)
class DecisionValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    finding_count: int = 0
    final_finding_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "finding_count": self.finding_count,
            "final_finding_count": self.final_finding_count,
        }


def validate_findings_against_execution_plan(
    findings: list[dict[str, Any]] | None,
    execution_plan: dict[str, Any] | None,
) -> DecisionValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(findings, list):
        return DecisionValidationResult(False, ["findings must be a list."])
    if not isinstance(execution_plan, dict):
        return DecisionValidationResult(False, ["execution_plan must be a dictionary."])

    plan_clauses = execution_plan.get("clauses")
    if not isinstance(plan_clauses, list):
        return DecisionValidationResult(
            False,
            ["execution_plan.clauses must be a list."],
            finding_count=len(findings),
        )
    plans_by_clause = {
        str(plan.get("clause_id")): plan
        for plan in plan_clauses
        if isinstance(plan, dict) and plan.get("clause_id")
    }
    catalog = get_clause_catalog()
    final_finding_count = 0

    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(f"findings[{index}] must be a dictionary.")
            continue
        clause_id = str(finding.get("clause_id") or "")
        status = str(finding.get("status") or "")
        plan = plans_by_clause.get(clause_id)
        if plan is None:
            errors.append(f"findings[{index}] has no execution plan for clause {clause_id!r}.")
            continue

        clause = catalog.get(clause_id)
        if clause and finding.get("reference") != clause.gigw_reference:
            errors.append(f"{clause_id}: finding reference does not match the official catalog.")

        confidence = finding.get("confidence")
        confidence_ceiling = plan.get("confidence_ceiling")
        judgement_status = status in FINAL_STATUSES or status in BOUNDED_STATUSES
        if judgement_status and (
            not isinstance(confidence, int | float) or isinstance(confidence, bool)
        ):
            errors.append(f"{clause_id}: judgement confidence must be numeric.")
        elif (
            judgement_status
            and isinstance(confidence_ceiling, int | float)
            and not isinstance(confidence_ceiling, bool)
            and float(confidence) > float(confidence_ceiling)
        ):
            errors.append(
                f"{clause_id}: finding confidence {float(confidence):.3f} exceeds "
                f"the clause ceiling {float(confidence_ceiling):.3f}."
            )

        if status in FINAL_STATUSES:
            final_finding_count += 1
            if status not in (plan.get("allowed_final_statuses") or []):
                errors.append(
                    f"{clause_id}: status {status!r} is a final judgement but the execution "
                    "plan does not permit that final status."
                )
            if not finding.get("evidence_locations"):
                errors.append(
                    f"{clause_id}: final judgement has no page-level evidence_locations."
                )
        elif status in BOUNDED_STATUSES:
            if not plan.get("execution_allowed"):
                errors.append(
                    f"{clause_id}: bounded judgement cannot execute because required evidence "
                    "or checker capability is unavailable."
                )
            if not finding.get("evidence_locations"):
                errors.append(
                    f"{clause_id}: bounded judgement has no page-level evidence_locations."
                )
        elif status in NON_JUDGEMENT_STATUSES:
            if status == "manual" and not finding.get("manual_review_reason"):
                warnings.append(f"{clause_id}: manual review item lacks a review reason.")
        else:
            errors.append(f"{clause_id}: unsupported finding status {status!r}.")

        if judgement_status:
            cited_ids = _cited_evidence_ids(finding)
            allowed_ids = {str(evidence_id) for evidence_id in plan.get("evidence_ids") or []}
            unknown_ids = sorted(cited_ids - allowed_ids)
            if unknown_ids:
                errors.append(
                    f"{clause_id}: finding cites evidence IDs outside the execution plan: "
                    + ", ".join(unknown_ids)
                )

    return DecisionValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        finding_count=len(findings),
        final_finding_count=final_finding_count,
    )
