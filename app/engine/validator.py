from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.engine.contracts import ExecutionDisposition
from app.knowledge.clauses_loader import get_clause_catalog


@dataclass(frozen=True)
class ExecutionPlanValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    clause_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "clause_count": self.clause_count,
        }


def validate_execution_plan(
    plan: dict[str, Any] | None,
    evidence_graph: dict[str, Any] | None = None,
) -> ExecutionPlanValidationResult:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(plan, dict):
        return ExecutionPlanValidationResult(False, ["Execution plan must be a dictionary."])
    if plan.get("schema_version") != "1.0":
        errors.append("Execution plan schema_version must be '1.0'.")
    clauses = plan.get("clauses")
    if not isinstance(clauses, list):
        return ExecutionPlanValidationResult(False, [*errors, "Execution plan clauses must be a list."])

    catalog = get_clause_catalog()
    catalog_ids = {clause.clause_id for clause in catalog.all()}
    clause_ids = [str(record.get("clause_id") or "") for record in clauses if isinstance(record, dict)]
    if len(clause_ids) != len(set(clause_ids)):
        errors.append("Execution plan contains duplicate clause IDs.")
    if catalog_ids - set(clause_ids):
        errors.append("Execution plan is missing official clauses: " + ", ".join(sorted(catalog_ids - set(clause_ids))))
    if set(clause_ids) - catalog_ids:
        errors.append("Execution plan contains unknown clauses: " + ", ".join(sorted(set(clause_ids) - catalog_ids)))
    if plan.get("clause_count") != len(clauses):
        errors.append("Execution plan clause_count does not match clauses.")

    valid_dispositions = {disposition.value for disposition in ExecutionDisposition}
    graph_evidence_ids = {
        str(item.get("evidence_id"))
        for item in (evidence_graph or {}).get("evidence_items") or []
        if isinstance(item, dict) and item.get("evidence_id")
    }
    for index, record in enumerate(clauses):
        if not isinstance(record, dict):
            errors.append(f"clauses[{index}] must be a dictionary.")
            continue
        clause_id = str(record.get("clause_id") or "")
        official = catalog.get(clause_id)
        if official:
            if record.get("official_statement") != official.statement:
                errors.append(f"{clause_id}: official_statement does not match catalog.")
            if record.get("reference") != official.gigw_reference:
                errors.append(f"{clause_id}: reference does not match catalog.")
            if record.get("catalog_record_hash") != official.catalog_record_hash:
                errors.append(f"{clause_id}: catalog_record_hash does not match catalog.")
        if str(record.get("disposition") or "") not in valid_dispositions:
            errors.append(f"{clause_id}: invalid disposition.")
        if not isinstance(record.get("execution_allowed"), bool):
            errors.append(f"{clause_id}: execution_allowed must be a boolean.")
        if not isinstance(record.get("final_judgement_allowed"), bool):
            errors.append(f"{clause_id}: final_judgement_allowed must be a boolean.")
        allowed_final_statuses = record.get("allowed_final_statuses")
        if not isinstance(allowed_final_statuses, list) or any(
            status not in {"pass", "fail", "not_applicable"}
            for status in allowed_final_statuses or []
        ):
            errors.append(
                f"{clause_id}: allowed_final_statuses must contain only supported final statuses."
            )
        if record.get("final_judgement_allowed") and not record.get("execution_allowed"):
            errors.append(
                f"{clause_id}: final_judgement_allowed requires execution_allowed."
            )
        if record.get("final_judgement_allowed") and not allowed_final_statuses:
            errors.append(
                f"{clause_id}: final_judgement_allowed requires at least one allowed final status."
            )
        confidence_ceiling = record.get("confidence_ceiling")
        if (
            not isinstance(confidence_ceiling, int | float)
            or isinstance(confidence_ceiling, bool)
            or not 0 <= float(confidence_ceiling) <= 1
        ):
            errors.append(f"{clause_id}: confidence_ceiling must be between 0 and 1.")
        if (
            record.get("implementation_status") == "partially_implemented"
            and record.get("final_judgement_allowed")
        ):
            limitations = [str(item) for item in record.get("limitations") or []]
            if not any("covers only part" in item for item in limitations):
                errors.append(
                    f"{clause_id}: partially implemented final judgement requires an explicit coverage limitation."
                )
            if isinstance(confidence_ceiling, int | float) and not isinstance(confidence_ceiling, bool):
                if float(confidence_ceiling) > 0.8:
                    errors.append(
                        f"{clause_id}: partially implemented final judgement confidence ceiling must not exceed 0.8."
                    )
        evidence_ids = record.get("evidence_ids")
        if not isinstance(evidence_ids, list):
            errors.append(f"{clause_id}: evidence_ids must be a list.")
        elif evidence_graph is not None and any(evidence_id not in graph_evidence_ids for evidence_id in evidence_ids):
            errors.append(f"{clause_id}: execution plan references unknown evidence IDs.")
        if (
            record.get("implementation_status") == "partially_implemented"
            and not any("covers only part" in str(item) for item in record.get("limitations") or [])
        ):
            warnings.append(f"{clause_id}: partially implemented checker lacks an explicit coverage limitation.")

    return ExecutionPlanValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        clause_count=len(clauses),
    )
