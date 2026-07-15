from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.knowledge.clauses_loader import DEFAULT_CATALOG_PATH, get_clause_catalog


DEFAULT_AUTOMATION_MATRIX_PATH = Path(__file__).with_name("automation_matrix.json")

IMPLEMENTATION_STATUSES = {
    "implemented",
    "partially_implemented",
    "planned",
    "manual_review_placeholder",
    "backend_required",
}
PUBLIC_TESTABILITY = {
    "public",
    "partial_public",
    "backend_required",
    "not_publicly_testable",
}
PRIMARY_METHODS = {
    "rule",
    "browser_automation",
    "accessibility_engine",
    "security_passive",
    "backend_audit",
    "manual",
    "nlp",
    "vlm",
}
AI_ROLES = {
    "none",
    "rag_mapping",
    "llm_fix_generation",
    "nlp_judgement",
    "vlm_judgement",
    "browser_judgement",
    "accessibility_mapping",
    "document_judgement",
    "confidence_scoring",
    "explanation_only",
}

REQUIRED_ENTRY_FIELDS = {
    "clause_id",
    "catalog_automation_level",
    "catalog_check_method",
    "implementation_status",
    "public_testability",
    "best_possible_automation",
    "primary_method",
    "supporting_tools",
    "ai_roles",
    "required_evidence",
    "confidence_ceiling",
    "false_positive_risks",
    "evidence_channels",
    "automation_strategy",
    "human_review_policy",
    "page_level_mapping",
    "notes",
}


@dataclass
class AutomationMatrixValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    entry_count: int = 0
    implementation_counts: dict[str, int] = field(default_factory=dict)
    method_counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "entry_count": self.entry_count,
            "implementation_counts": self.implementation_counts,
            "method_counts": self.method_counts,
        }


def load_automation_matrix(path: str | Path = DEFAULT_AUTOMATION_MATRIX_PATH) -> dict[str, Any]:
    matrix_path = Path(path)
    return json.loads(matrix_path.read_text(encoding="utf-8"))


def validate_automation_matrix_payload(payload: dict[str, Any]) -> AutomationMatrixValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    metadata = payload.get("metadata")
    entries = payload.get("entries")
    if not isinstance(metadata, dict):
        errors.append("metadata must be an object")
        metadata = {}
    if not isinstance(entries, list):
        errors.append("entries must be an array")
        entries = []

    catalog = get_clause_catalog()
    catalog_by_id = {clause.clause_id: clause for clause in catalog.all()}
    catalog_ids = set(catalog_by_id)
    entry_ids = [str(entry.get("clause_id", "")) for entry in entries if isinstance(entry, dict)]
    entry_id_set = set(entry_ids)

    expected_total = metadata.get("expected_total_clauses")
    if expected_total != len(catalog_ids):
        errors.append(
            f"metadata.expected_total_clauses must equal catalog size {len(catalog_ids)}"
        )

    for missing_id in sorted(catalog_ids - entry_id_set):
        errors.append(f"missing automation matrix entry for clause_id {missing_id}")
    for extra_id in sorted(entry_id_set - catalog_ids):
        errors.append(f"automation matrix references unknown clause_id {extra_id}")

    duplicate_ids = sorted({clause_id for clause_id in entry_ids if entry_ids.count(clause_id) > 1})
    for clause_id in duplicate_ids:
        errors.append(f"duplicate automation matrix entry for clause_id {clause_id}")

    implementation_counter: Counter[str] = Counter()
    method_counter: Counter[str] = Counter()

    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entries[{index}] must be an object")
            continue

        clause_id = str(entry.get("clause_id") or f"entries[{index}]")
        missing_fields = sorted(REQUIRED_ENTRY_FIELDS - set(entry))
        for field_name in missing_fields:
            errors.append(f"{clause_id}: missing required field {field_name}")

        clause = catalog_by_id.get(clause_id)
        if clause:
            if entry.get("catalog_automation_level") != clause.automation_level.value:
                errors.append(f"{clause_id}: catalog_automation_level does not match catalog")
            if entry.get("catalog_check_method") != clause.check_method.value:
                errors.append(f"{clause_id}: catalog_check_method does not match catalog")

        implementation_status = entry.get("implementation_status")
        if implementation_status not in IMPLEMENTATION_STATUSES:
            errors.append(f"{clause_id}: invalid implementation_status={implementation_status!r}")
        else:
            implementation_counter[str(implementation_status)] += 1

        public_testability = entry.get("public_testability")
        if public_testability not in PUBLIC_TESTABILITY:
            errors.append(f"{clause_id}: invalid public_testability={public_testability!r}")

        primary_method = entry.get("primary_method")
        if primary_method not in PRIMARY_METHODS:
            errors.append(f"{clause_id}: invalid primary_method={primary_method!r}")
        else:
            method_counter[str(primary_method)] += 1

        for field_name in (
            "supporting_tools",
            "ai_roles",
            "required_evidence",
            "false_positive_risks",
            "evidence_channels",
            "human_review_policy",
        ):
            if not isinstance(entry.get(field_name), list):
                errors.append(f"{clause_id}: {field_name} must be an array")

        for ai_role in entry.get("ai_roles", []):
            if ai_role not in AI_ROLES:
                errors.append(f"{clause_id}: invalid ai_role={ai_role!r}")

        confidence_ceiling = entry.get("confidence_ceiling")
        if not isinstance(confidence_ceiling, int | float) or not 0 <= confidence_ceiling <= 1:
            errors.append(f"{clause_id}: confidence_ceiling must be between 0 and 1")

        if not entry.get("required_evidence"):
            errors.append(f"{clause_id}: required_evidence cannot be empty")
        if not entry.get("evidence_channels"):
            errors.append(f"{clause_id}: evidence_channels cannot be empty")
        if not isinstance(entry.get("automation_strategy"), str) or not entry.get("automation_strategy", "").strip():
            errors.append(f"{clause_id}: automation_strategy cannot be empty")
        if not isinstance(entry.get("page_level_mapping"), str) or not entry.get("page_level_mapping", "").strip():
            errors.append(f"{clause_id}: page_level_mapping cannot be empty")

        if implementation_status == "implemented" and confidence_ceiling < 0.75:
            warnings.append(f"{clause_id}: implemented check has low confidence ceiling")

        if implementation_status == "backend_required" and public_testability != "backend_required":
            errors.append(f"{clause_id}: backend_required status must use backend_required public_testability")

    return AutomationMatrixValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        entry_count=len(entries),
        implementation_counts=dict(implementation_counter),
        method_counts=dict(method_counter),
    )


def validate_automation_matrix_file(
    path: str | Path = DEFAULT_AUTOMATION_MATRIX_PATH,
) -> AutomationMatrixValidationResult:
    return validate_automation_matrix_payload(load_automation_matrix(path))
