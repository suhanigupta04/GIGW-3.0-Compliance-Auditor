from __future__ import annotations

import json
from hashlib import sha256
from typing import Any, Mapping


CATALOG_RECORD_HASH_ALGORITHM = "sha256-canonical-json-v1"

# These fields describe the catalog's transcription and its official-source
# location. Implementation policy such as automation level, severity and tags
# is intentionally excluded.
CATALOG_RECORD_HASH_FIELDS = (
    "clause_id",
    "domain",
    "guideline_number",
    "title",
    "statement",
    "benefit",
    "government_action",
    "developer_action",
    "evaluator_action",
    "gigw_reference",
    "wcag_reference",
    "guideline_version",
    "source_url",
    "source_last_updated",
    "source_section",
    "source_line_start",
    "source_line_end",
)


def _canonical_field_value(field_name: str, value: Any) -> Any:
    if field_name == "guideline_number" and value is not None:
        return str(value)
    if field_name == "guideline_version":
        return str(value or "GIGW 3.0")
    return value


def catalog_record_hash_payload(clause: Mapping[str, Any]) -> dict[str, Any]:
    """Return the versioned canonical payload used for catalog integrity."""

    return {
        "algorithm": CATALOG_RECORD_HASH_ALGORITHM,
        "record": {
            field_name: _canonical_field_value(field_name, clause.get(field_name))
            for field_name in CATALOG_RECORD_HASH_FIELDS
        },
    }


def compute_catalog_record_hash(clause: Mapping[str, Any]) -> str:
    """Hash the exact catalog transcription without claiming raw-source identity."""

    canonical = json.dumps(
        catalog_record_hash_payload(clause),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256(canonical.encode("utf-8")).hexdigest()
