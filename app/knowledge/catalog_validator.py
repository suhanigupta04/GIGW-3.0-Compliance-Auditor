from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.enums import AutomationLevel, CheckMethod, Domain, Severity
from app.knowledge.catalog_provenance import (
    CATALOG_RECORD_HASH_ALGORITHM,
    compute_catalog_record_hash,
)
from app.knowledge.clauses_loader import DEFAULT_CATALOG_PATH


REQUIRED_METADATA_FIELDS = {
    "schema_version",
    "guideline_version",
    "catalog_status",
    "last_verified_at",
    "source_last_updated",
    "sources",
    "expected_total_clauses",
    "expected_domain_counts",
}

REQUIRED_CLAUSE_FIELDS = {
    "clause_id",
    "domain",
    "guideline_number",
    "title",
    "statement",
    "benefit",
    "government_action",
    "developer_action",
    "evaluator_action",
    "automation_level",
    "severity",
    "check_method",
    "gigw_reference",
    "source_url",
    "source_last_updated",
}

FULL_CATALOG_STATUSES = {"complete", "official_full"}
PROVENANCE_FIELDS = {
    "source_section",
    "source_line_start",
    "source_line_end",
    "catalog_record_hash",
}


@dataclass
class CatalogValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    clause_count: int = 0
    domain_counts: dict[str, int] = field(default_factory=dict)
    expected_total_clauses: int | None = None
    expected_domain_counts: dict[str, int] = field(default_factory=dict)
    catalog_status: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "clause_count": self.clause_count,
            "domain_counts": self.domain_counts,
            "expected_total_clauses": self.expected_total_clauses,
            "expected_domain_counts": self.expected_domain_counts,
            "catalog_status": self.catalog_status,
        }


def _is_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list | dict):
        return bool(value)
    return True


def _validate_enum(value: Any, enum_type: type, field_name: str, clause_id: str) -> str | None:
    try:
        enum_type(value)
    except ValueError:
        return f"{clause_id}: invalid {field_name}={value!r}"
    return None


def validate_catalog_payload(payload: dict[str, Any]) -> CatalogValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    metadata = payload.get("metadata")
    clauses = payload.get("clauses")

    if not isinstance(metadata, dict):
        errors.append("metadata must be an object")
        metadata = {}
    if not isinstance(clauses, list):
        errors.append("clauses must be an array")
        clauses = []

    missing_metadata = sorted(REQUIRED_METADATA_FIELDS - set(metadata))
    for field_name in missing_metadata:
        errors.append(f"metadata missing required field: {field_name}")

    catalog_status = metadata.get("catalog_status")
    provenance_required = bool(metadata.get("provenance_required", False))
    record_hash_algorithm = metadata.get("catalog_record_hash_algorithm")
    expected_total = metadata.get("expected_total_clauses")
    expected_domain_counts = metadata.get("expected_domain_counts") or {}

    if record_hash_algorithm != CATALOG_RECORD_HASH_ALGORITHM:
        errors.append(
            "metadata.catalog_record_hash_algorithm must be "
            f"{CATALOG_RECORD_HASH_ALGORITHM!r}"
        )

    if not isinstance(expected_domain_counts, dict):
        errors.append("metadata.expected_domain_counts must be an object")
        expected_domain_counts = {}

    for source in metadata.get("sources", []):
        if not isinstance(source, str) or not source.startswith("https://"):
            errors.append(f"metadata source must be an HTTPS URL: {source!r}")

    clause_ids: list[str] = []
    domain_counter: Counter[str] = Counter()

    for index, clause in enumerate(clauses):
        if not isinstance(clause, dict):
            errors.append(f"clauses[{index}] must be an object")
            continue

        clause_id = str(clause.get("clause_id") or f"clauses[{index}]")
        clause_ids.append(clause_id)

        missing_fields = sorted(REQUIRED_CLAUSE_FIELDS - set(clause))
        for field_name in missing_fields:
            errors.append(f"{clause_id}: missing required field {field_name}")

        for field_name in REQUIRED_CLAUSE_FIELDS:
            if field_name in clause and not _is_non_empty(clause[field_name]):
                errors.append(f"{clause_id}: required field {field_name} is empty")

        for field_name, enum_type in {
            "domain": Domain,
            "automation_level": AutomationLevel,
            "severity": Severity,
            "check_method": CheckMethod,
        }.items():
            if field_name in clause:
                enum_error = _validate_enum(clause[field_name], enum_type, field_name, clause_id)
                if enum_error:
                    errors.append(enum_error)

        domain = clause.get("domain")
        if isinstance(domain, str):
            domain_counter[domain] += 1

        source_url = clause.get("source_url")
        if source_url and not str(source_url).startswith("https://"):
            errors.append(f"{clause_id}: source_url must be an HTTPS URL")

        missing_provenance = sorted(
            field_name
            for field_name in PROVENANCE_FIELDS
            if field_name not in clause or not _is_non_empty(clause[field_name])
        )
        if missing_provenance:
            message = f"{clause_id}: missing provenance fields {', '.join(missing_provenance)}"
            if provenance_required or catalog_status in FULL_CATALOG_STATUSES:
                errors.append(message)
            else:
                warnings.append(message)

        line_start = clause.get("source_line_start")
        line_end = clause.get("source_line_end")
        if line_start is not None and (not isinstance(line_start, int) or line_start <= 0):
            errors.append(f"{clause_id}: source_line_start must be a positive integer")
        if line_end is not None and (not isinstance(line_end, int) or line_end <= 0):
            errors.append(f"{clause_id}: source_line_end must be a positive integer")
        if isinstance(line_start, int) and isinstance(line_end, int) and line_end < line_start:
            errors.append(f"{clause_id}: source_line_end must be >= source_line_start")

        record_hash = clause.get("catalog_record_hash")
        if _is_non_empty(record_hash):
            expected_record_hash = compute_catalog_record_hash(clause)
            if record_hash != expected_record_hash:
                errors.append(f"{clause_id}: catalog_record_hash does not match the clause record")

        if clause.get("deprecated") and not clause.get("replaced_by"):
            warnings.append(f"{clause_id}: deprecated clause has no replaced_by value")

    duplicate_ids = sorted({clause_id for clause_id in clause_ids if clause_ids.count(clause_id) > 1})
    for clause_id in duplicate_ids:
        errors.append(f"duplicate clause_id: {clause_id}")

    domain_counts = dict(domain_counter)
    clause_count = len(clauses)

    if isinstance(expected_total, int) and clause_count != expected_total:
        message = f"catalog has {clause_count} clauses; expected {expected_total}"
        if catalog_status in FULL_CATALOG_STATUSES:
            errors.append(message)
        else:
            warnings.append(message)

    for domain, expected_count in expected_domain_counts.items():
        actual_count = domain_counts.get(domain, 0)
        if actual_count != expected_count:
            message = f"domain {domain!r} has {actual_count} clauses; expected {expected_count}"
            if catalog_status in FULL_CATALOG_STATUSES:
                errors.append(message)
            else:
                warnings.append(message)

    return CatalogValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        clause_count=clause_count,
        domain_counts=domain_counts,
        expected_total_clauses=expected_total if isinstance(expected_total, int) else None,
        expected_domain_counts=expected_domain_counts,
        catalog_status=str(catalog_status) if catalog_status else None,
    )


def validate_catalog_file(path: str | Path = DEFAULT_CATALOG_PATH) -> CatalogValidationResult:
    catalog_path = Path(path)
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    return validate_catalog_payload(payload)
