from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


GATED_AI_ROLES = {
    "rag_mapping",
    "nlp_judgement",
    "vlm_judgement",
    "browser_judgement",
    "accessibility_mapping",
    "document_judgement",
}


def _finding_ai_roles(finding: dict[str, Any]) -> set[str]:
    metadata = finding.get("metadata") or {}
    return {
        str(role)
        for role in metadata.get("ai_roles") or []
        if str(role) in GATED_AI_ROLES
    }


def _ready_layers(ai_layer_readiness: dict[str, Any] | None) -> set[str]:
    layers = (ai_layer_readiness or {}).get("layers") or {}
    return {
        str(layer_id)
        for layer_id, layer in layers.items()
        if isinstance(layer, dict) and layer.get("ready_for_scoring")
    }


def gate_ai_findings_for_scoring(
    ai_execution: dict[str, Any] | None,
    ai_layer_readiness: dict[str, Any] | None,
) -> dict[str, Any]:
    """Filter validated AI findings through benchmark layer readiness.

    Model-output validation proves that a response is well-formed, evidence-cited,
    and compatible with its task packet. It does not prove that the AI layer is
    calibrated enough to affect compliance scoring. This gate enforces that
    second condition.
    """

    ai_execution = ai_execution or {}
    ready_layers = _ready_layers(ai_layer_readiness)
    accepted_for_scoring: list[dict[str, Any]] = []
    blocked_findings: list[dict[str, Any]] = []

    for finding in ai_execution.get("accepted_findings") or []:
        if not isinstance(finding, dict):
            continue
        roles = _finding_ai_roles(finding)
        missing_layers = sorted(roles - ready_layers)
        if roles and not missing_layers:
            accepted_for_scoring.append(finding)
            continue

        blocked_findings.append(
            {
                "clause_id": finding.get("clause_id"),
                "status": finding.get("status"),
                "ai_task_id": (finding.get("metadata") or {}).get("ai_task_id"),
                "ai_roles": sorted(roles),
                "blocked_layers": missing_layers or sorted(GATED_AI_ROLES - ready_layers),
                "reasons": [
                    "ai_layer_not_ready_for_scoring",
                    *[
                        f"{layer_id}_not_ready_for_scoring"
                        for layer_id in (missing_layers or sorted(GATED_AI_ROLES - ready_layers))
                    ],
                ],
                "finding": finding,
            }
        )

    reason_counts = Counter(
        reason
        for blocked in blocked_findings
        for reason in blocked.get("reasons") or []
    )
    return {
        "schema_version": "1.0",
        "input_accepted_ai_finding_count": len(ai_execution.get("accepted_findings") or []),
        "scoring_accepted_ai_finding_count": len(accepted_for_scoring),
        "blocked_ai_finding_count": len(blocked_findings),
        "ready_layers": sorted(ready_layers),
        "blocked_findings": blocked_findings,
        "accepted_findings": accepted_for_scoring,
        "summary": {
            "input_accepted_ai_finding_count": len(ai_execution.get("accepted_findings") or []),
            "scoring_accepted_ai_finding_count": len(accepted_for_scoring),
            "blocked_ai_finding_count": len(blocked_findings),
            "ready_layers": sorted(ready_layers),
            "block_reason_counts": dict(reason_counts),
            "gate_note": (
                "Validated AI findings enter scoring only when every required "
                "RAG, NLP, VLM, browser, accessibility, or document judgement "
                "layer for that finding is benchmark-ready."
            ),
        },
    }


@dataclass(frozen=True)
class AIScoringGateValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
        }


def _finding_key(finding: dict[str, Any]) -> str:
    metadata = finding.get("metadata") or {}
    return "|".join(
        [
            str(metadata.get("ai_task_id") or ""),
            str(finding.get("clause_id") or ""),
            str(finding.get("status") or ""),
        ]
    )


def merge_ai_findings_for_engine(
    candidate_findings: list[dict[str, Any]] | None,
    ai_scoring_gate: dict[str, Any] | None,
    ai_scoring_gate_validation: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Merge scoring-ready AI findings into the engine candidate stream.

    The merge is intentionally separate from the readiness gate. The gate decides
    which validated model findings are eligible for scoring; this function
    records whether those findings were actually admitted into the engine input.
    """

    findings = [
        finding
        for finding in (candidate_findings or [])
        if isinstance(finding, dict)
    ]
    gate = ai_scoring_gate or {}
    validation = ai_scoring_gate_validation or {}
    accepted_ai_findings = [
        finding
        for finding in gate.get("accepted_findings") or []
        if isinstance(finding, dict)
    ]
    validation_valid = validation.get("valid", True)
    if validation_valid is False:
        trace = {
            "schema_version": "1.0",
            "merge_status": "blocked_invalid_ai_scoring_gate",
            "input_finding_count": len(findings),
            "scoring_accepted_ai_finding_count": len(accepted_ai_findings),
            "merged_ai_finding_count": 0,
            "duplicate_ai_finding_count": 0,
            "blocked_ai_finding_count": int(gate.get("blocked_ai_finding_count") or 0),
            "output_finding_count": len(findings),
            "errors": list(validation.get("errors") or []),
            "merge_note": (
                "No AI findings were merged because the AI scoring gate validation failed."
            ),
        }
        return findings, trace

    existing_keys = {_finding_key(finding) for finding in findings}
    merged: list[dict[str, Any]] = []
    duplicate_count = 0
    for finding in accepted_ai_findings:
        key = _finding_key(finding)
        if key in existing_keys:
            duplicate_count += 1
            continue
        existing_keys.add(key)
        merged.append(finding)

    output_findings = [*findings, *merged]
    trace = {
        "schema_version": "1.0",
        "merge_status": "completed",
        "input_finding_count": len(findings),
        "scoring_accepted_ai_finding_count": len(accepted_ai_findings),
        "merged_ai_finding_count": len(merged),
        "duplicate_ai_finding_count": duplicate_count,
        "blocked_ai_finding_count": int(gate.get("blocked_ai_finding_count") or 0),
        "output_finding_count": len(output_findings),
        "merged_clause_ids": sorted(
            {
                str(finding.get("clause_id"))
                for finding in merged
                if finding.get("clause_id")
            }
        ),
        "merge_note": (
            "Only AI findings accepted by the benchmark-readiness scoring gate are merged "
            "into the engine candidate stream. The audit engine still applies execution-plan "
            "validation before scoring."
        ),
    }
    return output_findings, trace


def validate_ai_scoring_gate(
    ai_execution: dict[str, Any] | None,
    ai_layer_readiness: dict[str, Any] | None,
    ai_scoring_gate: dict[str, Any] | None,
) -> AIScoringGateValidationResult:
    """Validate that AI scoring-gate output matches execution and readiness state."""

    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(ai_execution, dict):
        return AIScoringGateValidationResult(False, ["ai_execution must be a dictionary."])
    if not isinstance(ai_layer_readiness, dict):
        return AIScoringGateValidationResult(
            False, ["ai_layer_readiness must be a dictionary."]
        )
    if not isinstance(ai_scoring_gate, dict):
        return AIScoringGateValidationResult(False, ["ai_scoring_gate must be a dictionary."])

    expected_gate = gate_ai_findings_for_scoring(ai_execution, ai_layer_readiness)
    execution_findings = [
        finding
        for finding in ai_execution.get("accepted_findings") or []
        if isinstance(finding, dict)
    ]
    accepted_findings = [
        finding
        for finding in ai_scoring_gate.get("accepted_findings") or []
        if isinstance(finding, dict)
    ]
    blocked_findings = [
        item
        for item in ai_scoring_gate.get("blocked_findings") or []
        if isinstance(item, dict)
    ]

    expected_accepted_keys = {
        _finding_key(finding) for finding in expected_gate["accepted_findings"]
    }
    actual_accepted_keys = {_finding_key(finding) for finding in accepted_findings}
    if actual_accepted_keys != expected_accepted_keys:
        errors.append("ai_scoring_gate.accepted_findings does not match readiness gate output.")

    expected_blocked_keys = {
        _finding_key(item.get("finding") or {}) for item in expected_gate["blocked_findings"]
    }
    actual_blocked_keys = {
        _finding_key(item.get("finding") or {}) for item in blocked_findings
    }
    if actual_blocked_keys != expected_blocked_keys:
        errors.append("ai_scoring_gate.blocked_findings does not match readiness gate output.")

    if int(ai_scoring_gate.get("input_accepted_ai_finding_count") or 0) != len(
        execution_findings
    ):
        errors.append("ai_scoring_gate input accepted-finding count is inconsistent.")
    if int(ai_scoring_gate.get("scoring_accepted_ai_finding_count") or 0) != len(
        accepted_findings
    ):
        errors.append("ai_scoring_gate scoring accepted-finding count is inconsistent.")
    if int(ai_scoring_gate.get("blocked_ai_finding_count") or 0) != len(blocked_findings):
        errors.append("ai_scoring_gate blocked-finding count is inconsistent.")

    summary = ai_scoring_gate.get("summary") or {}
    for key in (
        "input_accepted_ai_finding_count",
        "scoring_accepted_ai_finding_count",
        "blocked_ai_finding_count",
    ):
        if int(summary.get(key) or 0) != int(ai_scoring_gate.get(key) or 0):
            errors.append(f"ai_scoring_gate.summary.{key} does not match top-level count.")

    if execution_findings and not (ai_layer_readiness.get("layers") or {}):
        warnings.append("accepted AI findings exist but no layer readiness records are attached.")

    return AIScoringGateValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
    )
