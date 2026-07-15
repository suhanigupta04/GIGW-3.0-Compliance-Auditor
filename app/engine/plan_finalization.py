from __future__ import annotations

from typing import Any

from app.knowledge.clauses_loader import get_clause_catalog


FINAL_STATUSES = {"pass", "fail", "not_applicable"}
SCORABLE_STATUSES = {"pass", "fail"}


def _status_from_allowed_statuses(
    allowed_statuses: list[str],
    existing_findings: list[dict[str, Any]],
) -> str | None:
    """Choose the single final status proven by the execution plan.

    The planner only exposes final statuses when the clause-specific evidence
    gate is satisfied. If a concrete checker already produced a final failure,
    keep that failure. Otherwise prefer the most specific deterministic outcome
    from the plan.
    """

    normalized = [str(status) for status in allowed_statuses if str(status) in FINAL_STATUSES]
    if not normalized:
        return None
    if any(str(finding.get("status") or "") == "fail" for finding in existing_findings):
        return "fail"
    if normalized == ["fail"]:
        return "fail"
    if normalized == ["pass"]:
        return "pass"
    if normalized == ["not_applicable"]:
        return "not_applicable"
    if "pass" in normalized:
        return "pass"
    if "not_applicable" in normalized:
        return "not_applicable"
    if "fail" in normalized:
        return "fail"
    return None


def _locations_for_plan(plan: dict[str, Any]) -> list[dict[str, Any]]:
    evidence_ids = [str(evidence_id) for evidence_id in plan.get("evidence_ids") or []]
    return [
        {
            "evidence_id": evidence_id,
            "evidence_type": "execution_plan_evidence",
            "source": "audit_execution_plan",
            "signal": "final_judgement_input",
            "value": plan.get("clause_id"),
        }
        for evidence_id in evidence_ids
    ]


def _finding_from_plan(
    plan: dict[str, Any],
    status: str,
    existing_findings: list[dict[str, Any]],
) -> dict[str, Any]:
    clause = get_clause_catalog().require(str(plan["clause_id"]))
    confidence_ceiling = float(plan.get("confidence_ceiling") or 0.0)
    confidence = min(max(confidence_ceiling, 0.55), 0.95)
    if status == "not_applicable":
        confidence = min(confidence, 0.8)

    supporting_methods = sorted(
        {
            str(finding.get("method") or "")
            for finding in existing_findings
            if finding.get("method")
        }
    )
    status_label = {
        "pass": "compliant",
        "fail": "non-compliant",
        "not_applicable": "not applicable",
    }[status]
    return {
        "clause_id": clause.clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "status": status,
        "severity": clause.severity.value,
        "evidence": (
            f"The audit engine produced a final {status_label} judgement from the "
            f"clause-specific evidence gate for {clause.clause_id}. "
            f"Evidence channels used: {', '.join(plan.get('collected_evidence_channels') or []) or 'recorded evidence'}."
        ),
        "fix": (
            "Review the cited evidence if this result is unexpected; otherwise address "
            "failed clauses and rerun the audit."
            if status == "fail"
            else "Keep this evidence path covered in future audits."
        ),
        "automatable": True,
        "reference": clause.gigw_reference,
        "method": str(plan.get("primary_method") or clause.check_method.value),
        "automation_level": clause.automation_level.value,
        "confidence": confidence,
        "manual_review_reason": None,
        "evidence_locations": _locations_for_plan(plan),
        "metadata": {
            "source": "execution_plan_finalizer",
            "source_layer": "audit_engine",
            "implementation_status": plan.get("implementation_status"),
            "allowed_final_statuses": list(plan.get("allowed_final_statuses") or []),
            "supporting_methods": supporting_methods,
            "collected_evidence_channels": list(plan.get("collected_evidence_channels") or []),
            "confidence_ceiling": confidence_ceiling,
        },
    }


def finalize_findings_from_execution_plan(
    findings: list[dict[str, Any]],
    execution_plan: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Add one final finding per plan-approved clause.

    This is deliberately conservative: it never finalizes a clause unless the
    execution plan says final judgement is allowed and there is at least one
    planned evidence id for the clause. It replaces weaker partial/manual records
    for the same finalized clause so scoring remains clause-based rather than
    finding-count based.
    """

    input_findings = [finding for finding in findings if isinstance(finding, dict)]
    by_clause: dict[str, list[dict[str, Any]]] = {}
    for finding in input_findings:
        clause_id = str(finding.get("clause_id") or "")
        if clause_id:
            by_clause.setdefault(clause_id, []).append(finding)

    generated: dict[str, dict[str, Any]] = {}
    skipped: list[dict[str, Any]] = []
    for plan in execution_plan.get("clauses") or []:
        if not isinstance(plan, dict) or not plan.get("clause_id"):
            continue
        clause_id = str(plan["clause_id"])
        existing = by_clause.get(clause_id, [])
        if not plan.get("final_judgement_allowed"):
            continue
        if not plan.get("evidence_ids"):
            skipped.append({"clause_id": clause_id, "reason": "no_plan_evidence_ids"})
            continue
        existing_final = [
            finding
            for finding in existing
            if str(finding.get("status") or "") in FINAL_STATUSES
        ]
        if existing_final:
            continue
        status = _status_from_allowed_statuses(
            list(plan.get("allowed_final_statuses") or []),
            existing,
        )
        if not status:
            skipped.append({"clause_id": clause_id, "reason": "no_single_final_status"})
            continue
        generated[clause_id] = _finding_from_plan(plan, status, existing)

    finalized_clause_ids = set(generated)
    output_findings = [
        finding
        for finding in input_findings
        if str(finding.get("clause_id") or "") not in finalized_clause_ids
    ]
    output_findings.extend(generated[clause_id] for clause_id in sorted(generated))
    return output_findings, {
        "schema_version": "1.0",
        "generated_final_finding_count": len(generated),
        "generated_clause_ids": sorted(generated),
        "skipped_count": len(skipped),
        "skipped": skipped,
        "finalization_note": (
            "Final findings are generated only for clauses whose execution-plan "
            "gate allows a final judgement and whose plan cites collected evidence."
        ),
    }
