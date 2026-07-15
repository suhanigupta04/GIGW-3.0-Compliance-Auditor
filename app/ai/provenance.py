from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from app.ai.prompting import build_model_request_payload


def stable_json_hash(value: Any) -> str:
    """Hash a JSON-compatible value in a deterministic way."""

    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def build_ai_task_provenance(task: dict[str, Any]) -> dict[str, Any]:
    """Capture reproducible provenance for the exact model request contract."""

    request_payload = build_model_request_payload(task)
    return {
        "schema_version": "1.0",
        "task_id": task.get("task_id"),
        "clause_id": task.get("clause_id"),
        "recorded_at": datetime.now(UTC).isoformat(),
        "request_hash": stable_json_hash(request_payload),
        "response_schema_hash": stable_json_hash(request_payload.get("required_response_schema")),
        "evidence_packet_hash": stable_json_hash(request_payload.get("evidence_packet")),
        "retrieval_context_hash": stable_json_hash(request_payload.get("retrieval_context")),
        "catalog_record_hash": task.get("catalog_record_hash"),
        "reference": task.get("reference"),
    }


def build_candidate_provenance(candidate: dict[str, Any] | None) -> dict[str, Any]:
    candidate_payload = candidate or {}
    return {
        "candidate_hash": stable_json_hash(candidate_payload),
    }
