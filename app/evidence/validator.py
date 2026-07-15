from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


REQUIRED_EVIDENCE_FIELDS = (
    "evidence_id",
    "evidence_type",
    "source_layer",
    "summary",
    "confidence",
)
REQUIRED_PAGE_FIELDS = (
    "page_id",
    "status",
    "evidence_ids",
)
REQUIRED_CLAUSE_LINK_FIELDS = (
    "clause_id",
    "status",
    "evidence_ids",
)


@dataclass(frozen=True)
class EvidenceGraphValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    evidence_item_count: int = 0
    page_count: int = 0
    clause_link_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "evidence_item_count": self.evidence_item_count,
            "page_count": self.page_count,
            "clause_link_count": self.clause_link_count,
        }


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _missing_fields(record: dict[str, Any], required_fields: tuple[str, ...]) -> list[str]:
    return [field_name for field_name in required_fields if field_name not in record]


def _count_by(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    return dict(Counter(str(item.get(key)) for item in items))


def validate_evidence_graph(graph: dict[str, Any] | None) -> EvidenceGraphValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(graph, dict):
        return EvidenceGraphValidationResult(
            valid=False,
            errors=["Evidence graph must be a dictionary."],
        )

    if graph.get("schema_version") != "1.0":
        errors.append("Evidence graph schema_version must be '1.0'.")

    evidence_items = graph.get("evidence_items")
    pages = graph.get("pages")
    clause_links = graph.get("clause_evidence_links")
    summary = graph.get("summary") or {}

    if not isinstance(evidence_items, list):
        errors.append("evidence_items must be a list.")
        evidence_items = []
    if not isinstance(pages, list):
        errors.append("pages must be a list.")
        pages = []
    if not isinstance(clause_links, list):
        errors.append("clause_evidence_links must be a list.")
        clause_links = []

    evidence_ids: list[str] = []
    for index, item in enumerate(evidence_items):
        if not isinstance(item, dict):
            errors.append(f"evidence_items[{index}] must be a dictionary.")
            continue
        missing = _missing_fields(item, REQUIRED_EVIDENCE_FIELDS)
        if missing:
            errors.append(f"evidence_items[{index}] missing fields: {', '.join(missing)}.")
        evidence_id = item.get("evidence_id")
        if isinstance(evidence_id, str) and evidence_id:
            evidence_ids.append(evidence_id)
        else:
            errors.append(f"evidence_items[{index}] has an invalid evidence_id.")
        confidence = item.get("confidence")
        if not _is_number(confidence) or not 0 <= float(confidence) <= 1:
            errors.append(f"evidence_items[{index}] confidence must be between 0 and 1.")
        if not str(item.get("summary") or "").strip():
            errors.append(f"evidence_items[{index}] summary must not be empty.")

    duplicate_ids = sorted(
        evidence_id
        for evidence_id, count in Counter(evidence_ids).items()
        if count > 1
    )
    if duplicate_ids:
        errors.append(f"Duplicate evidence_id values: {', '.join(duplicate_ids[:10])}.")
    evidence_id_set = set(evidence_ids)

    for index, page in enumerate(pages):
        if not isinstance(page, dict):
            errors.append(f"pages[{index}] must be a dictionary.")
            continue
        missing = _missing_fields(page, REQUIRED_PAGE_FIELDS)
        if missing:
            errors.append(f"pages[{index}] missing fields: {', '.join(missing)}.")
        page_evidence_ids = page.get("evidence_ids")
        if not isinstance(page_evidence_ids, list):
            errors.append(f"pages[{index}].evidence_ids must be a list.")
            continue
        missing_ids = [
            evidence_id
            for evidence_id in page_evidence_ids
            if evidence_id not in evidence_id_set
        ]
        if missing_ids:
            errors.append(f"pages[{index}] references unknown evidence IDs: {', '.join(missing_ids[:10])}.")

    for index, link in enumerate(clause_links):
        if not isinstance(link, dict):
            errors.append(f"clause_evidence_links[{index}] must be a dictionary.")
            continue
        missing = _missing_fields(link, REQUIRED_CLAUSE_LINK_FIELDS)
        if missing:
            errors.append(f"clause_evidence_links[{index}] missing fields: {', '.join(missing)}.")
        link_evidence_ids = link.get("evidence_ids")
        if not isinstance(link_evidence_ids, list):
            errors.append(f"clause_evidence_links[{index}].evidence_ids must be a list.")
            continue
        if not link_evidence_ids:
            warnings.append(f"clause_evidence_links[{index}] has no evidence IDs.")
        missing_ids = [
            evidence_id
            for evidence_id in link_evidence_ids
            if evidence_id not in evidence_id_set
        ]
        if missing_ids:
            errors.append(
                f"clause_evidence_links[{index}] references unknown evidence IDs: "
                f"{', '.join(missing_ids[:10])}."
            )
        confidence = link.get("confidence")
        if confidence is not None and (not _is_number(confidence) or not 0 <= float(confidence) <= 1):
            errors.append(f"clause_evidence_links[{index}] confidence must be between 0 and 1.")

    expected_counts = {
        "page_count": len(pages),
        "evidence_item_count": len(evidence_items),
        "clause_link_count": len(clause_links),
    }
    for key, expected in expected_counts.items():
        actual = summary.get(key)
        if actual is not None and actual != expected:
            errors.append(f"summary.{key} is {actual}, expected {expected}.")

    evidence_type_counts = summary.get("evidence_type_counts")
    if isinstance(evidence_type_counts, dict) and evidence_type_counts != _count_by(evidence_items, "evidence_type"):
        errors.append("summary.evidence_type_counts does not match evidence_items.")

    source_layer_counts = summary.get("source_layer_counts")
    if isinstance(source_layer_counts, dict) and source_layer_counts != _count_by(evidence_items, "source_layer"):
        errors.append("summary.source_layer_counts does not match evidence_items.")

    return EvidenceGraphValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        evidence_item_count=len(evidence_items),
        page_count=len(pages),
        clause_link_count=len(clause_links),
    )
