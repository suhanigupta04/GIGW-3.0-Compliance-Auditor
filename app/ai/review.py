from __future__ import annotations

from collections import Counter
from typing import Any


def _finding_key(finding: dict[str, Any]) -> str:
    metadata = finding.get("metadata") or {}
    return "|".join(
        [
            str(metadata.get("ai_task_id") or ""),
            str(finding.get("clause_id") or ""),
            str(finding.get("status") or ""),
        ]
    )


def _compact_finding(finding: dict[str, Any]) -> dict[str, Any]:
    metadata = finding.get("metadata") or {}
    return {
        "finding_id": finding.get("finding_id"),
        "clause_id": finding.get("clause_id"),
        "domain": finding.get("domain"),
        "title": finding.get("title"),
        "status": finding.get("status"),
        "method": finding.get("method"),
        "confidence": finding.get("confidence"),
        "reference": finding.get("reference"),
        "evidence": finding.get("evidence"),
        "fix": finding.get("fix"),
        "evidence_locations": list(finding.get("evidence_locations") or []),
        "ai_task_id": metadata.get("ai_task_id"),
        "ai_roles": list(metadata.get("ai_roles") or []),
        "model_name": metadata.get("model_name"),
        "visual_input_ids": list(metadata.get("visual_input_ids") or []),
        "limitations": list(metadata.get("limitations") or []),
    }


def build_ai_review_observations(
    ai_execution: dict[str, Any] | None,
    ai_scoring_gate: dict[str, Any] | None,
    ai_layer_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Expose validated AI outputs for review without letting them alter scoring."""

    ai_execution = ai_execution or {}
    ai_scoring_gate = ai_scoring_gate or {}
    accepted_for_scoring = [
        finding
        for finding in ai_scoring_gate.get("accepted_findings") or []
        if isinstance(finding, dict)
    ]
    accepted_for_scoring_keys = {_finding_key(finding) for finding in accepted_for_scoring}
    blocked_by_key = {
        _finding_key(blocked.get("finding") or {}): blocked
        for blocked in ai_scoring_gate.get("blocked_findings") or []
        if isinstance(blocked, dict) and isinstance(blocked.get("finding"), dict)
    }

    observations: list[dict[str, Any]] = []
    for finding in ai_execution.get("accepted_findings") or []:
        if not isinstance(finding, dict):
            continue
        key = _finding_key(finding)
        blocked = blocked_by_key.get(key)
        observations.append(
            {
                "observation_type": "validated_ai_finding",
                "scoring_state": (
                    "accepted_for_scoring"
                    if key in accepted_for_scoring_keys
                    else "blocked_from_scoring"
                ),
                "blocked_layers": list((blocked or {}).get("blocked_layers") or []),
                "blocked_reasons": list((blocked or {}).get("reasons") or []),
                "finding": _compact_finding(finding),
            }
        )

    for abstention in ai_execution.get("abstentions") or []:
        if not isinstance(abstention, dict):
            continue
        observations.append(
            {
                "observation_type": "ai_abstention",
                "scoring_state": "not_a_finding",
                "task_id": abstention.get("task_id"),
                "clause_id": abstention.get("clause_id"),
                "reasons": list(abstention.get("reasons") or []),
                "warnings": list(abstention.get("warnings") or []),
            }
        )

    for rejected in ai_execution.get("rejected_outputs") or []:
        if not isinstance(rejected, dict):
            continue
        observations.append(
            {
                "observation_type": "rejected_ai_output",
                "scoring_state": "invalid_output",
                "task_id": rejected.get("task_id"),
                "clause_id": rejected.get("clause_id"),
                "reasons": list(rejected.get("reasons") or []),
                "warnings": list(rejected.get("warnings") or []),
            }
        )

    state_counts = Counter(str(item.get("scoring_state") or "unknown") for item in observations)
    type_counts = Counter(str(item.get("observation_type") or "unknown") for item in observations)
    readiness_summary = (ai_layer_readiness or {}).get("summary") or {}
    return {
        "schema_version": "1.0",
        "observation_count": len(observations),
        "observations": observations,
        "summary": {
            "observation_count": len(observations),
            "validated_ai_finding_count": type_counts.get("validated_ai_finding", 0),
            "accepted_for_scoring_count": state_counts.get("accepted_for_scoring", 0),
            "blocked_from_scoring_count": state_counts.get("blocked_from_scoring", 0),
            "abstention_count": type_counts.get("ai_abstention", 0),
            "rejected_output_count": type_counts.get("rejected_ai_output", 0),
            "scoring_state_counts": dict(state_counts),
            "observation_type_counts": dict(type_counts),
            "ready_ai_layer_count": readiness_summary.get("ready_layer_count", 0),
            "blocked_ai_layer_ids": list(readiness_summary.get("blocked_layer_ids") or []),
            "review_note": (
                "These are AI review observations, not final compliance results. "
                "Validated AI findings enter scoring only after benchmark readiness, "
                "AI scoring-gate validation, and the final audit-engine gate all pass."
            ),
        },
    }
