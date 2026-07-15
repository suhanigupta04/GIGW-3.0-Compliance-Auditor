from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from app.knowledge.clauses_loader import get_clause_catalog


FINAL_STATUSES = {"pass", "fail", "not_applicable"}
BOUNDED_STATUSES = {"partial"}
NON_JUDGEMENT_STATUSES = {"manual", "not_checked", "error"}


def _decision_summary(
    accepted_findings: list[dict[str, Any]],
    rejected_findings: list[dict[str, Any]],
    clause_outcomes: list[dict[str, Any]],
    plan_records: list[dict[str, Any]],
) -> dict[str, Any]:
    final_clause_ids = {
        str(finding.get("clause_id"))
        for finding in accepted_findings
        if str(finding.get("status") or "") in FINAL_STATUSES
    }
    scored_clause_ids = {
        str(finding.get("clause_id"))
        for finding in accepted_findings
        if str(finding.get("status") or "") in {"pass", "fail"}
    }
    bounded_clause_ids = {
        str(finding.get("clause_id"))
        for finding in accepted_findings
        if str(finding.get("status") or "") in BOUNDED_STATUSES
    }
    not_applicable_clause_ids = {
        str(finding.get("clause_id"))
        for finding in accepted_findings
        if str(finding.get("status") or "") == "not_applicable"
    }
    executable_clause_ids = {
        str(plan.get("clause_id"))
        for plan in plan_records
        if plan.get("execution_allowed")
    }
    final_allowed_clause_ids = {
        str(plan.get("clause_id"))
        for plan in plan_records
        if plan.get("final_judgement_allowed")
    }
    disposition_counts = Counter(str(plan.get("disposition") or "unknown") for plan in plan_records)
    implementation_counts = Counter(str(plan.get("implementation_status") or "unknown") for plan in plan_records)
    outcome_counts = Counter(str(outcome.get("outcome") or "unknown") for outcome in clause_outcomes)
    rejected_clause_ids = {
        str(rejected.get("clause_id"))
        for rejected in rejected_findings
        if rejected.get("clause_id")
    }
    official_clause_count = len(plan_records)
    return {
        "official_clause_count": official_clause_count,
        "executable_clause_count": len(executable_clause_ids),
        "final_judgement_allowed_clause_count": len(final_allowed_clause_ids),
        "accepted_final_judgement_clause_count": len(final_clause_ids),
        "scored_pass_fail_clause_count": len(scored_clause_ids),
        "not_applicable_clause_count": len(not_applicable_clause_ids),
        "bounded_observation_clause_count": len(bounded_clause_ids),
        "rejected_clause_count": len(rejected_clause_ids),
        "not_executed_clause_count": outcome_counts.get("not_executed", 0),
        "integrity_rejected_clause_count": outcome_counts.get("integrity_rejected", 0),
        "backend_evidence_required_clause_count": disposition_counts.get("backend_evidence_required", 0),
        "checker_not_implemented_clause_count": disposition_counts.get("blocked_checker_not_implemented", 0),
        "missing_evidence_clause_count": disposition_counts.get("blocked_missing_evidence", 0),
        "limited_checker_coverage_clause_count": disposition_counts.get("limited_checker_coverage", 0),
        "limited_evidence_clause_count": disposition_counts.get("limited_evidence", 0),
        "ready_for_current_checker_clause_count": disposition_counts.get("ready_for_current_checker", 0),
        "disposition_counts": dict(disposition_counts),
        "implementation_counts": dict(implementation_counts),
        "outcome_counts": dict(outcome_counts),
        "judged_clause_ids": sorted(final_clause_ids),
        "scored_clause_ids": sorted(scored_clause_ids),
        "bounded_observation_clause_ids": sorted(bounded_clause_ids),
        "rejected_clause_ids": sorted(rejected_clause_ids),
        "decision_note": (
            "Final pass/fail scoring uses only accepted final judgements. Bounded observations "
            "remain audit evidence but do not inflate compliance scoring. Clauses blocked by "
            "missing evidence, backend evidence, or unimplemented checkers remain explicitly counted."
        ),
    }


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


def _rejection_reasons(finding: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    status = str(finding.get("status") or "")
    clause = get_clause_catalog().get(str(finding.get("clause_id") or ""))
    if clause and finding.get("reference") != clause.gigw_reference:
        reasons.append("reference_does_not_match_official_catalog")
    confidence = finding.get("confidence")
    ceiling = plan.get("confidence_ceiling")
    judgement_status = status in FINAL_STATUSES or status in BOUNDED_STATUSES
    if judgement_status and (
        not isinstance(confidence, int | float) or isinstance(confidence, bool)
    ):
        reasons.append("judgement_confidence_missing_or_invalid")
    elif (
        judgement_status
        and isinstance(ceiling, int | float)
        and not isinstance(ceiling, bool)
        and float(confidence) > float(ceiling)
    ):
        reasons.append("confidence_exceeds_clause_ceiling")
    if status in FINAL_STATUSES:
        if not plan.get("final_judgement_allowed"):
            reasons.append("final_judgement_not_allowed_by_plan")
        if status not in (plan.get("allowed_final_statuses") or []):
            reasons.append("final_status_not_allowed")
        if not finding.get("evidence_locations"):
            reasons.append("final_judgement_missing_page_evidence")
    elif status in BOUNDED_STATUSES:
        if not plan.get("execution_allowed"):
            reasons.append("bounded_observation_not_executable")
        if not finding.get("evidence_locations"):
            reasons.append("bounded_observation_missing_page_evidence")
    elif status not in NON_JUDGEMENT_STATUSES:
        reasons.append("unsupported_finding_status")
    cited_ids = _cited_evidence_ids(finding)
    allowed_ids = {str(evidence_id) for evidence_id in plan.get("evidence_ids") or []}
    unknown_ids = sorted(cited_ids - allowed_ids)
    if judgement_status and unknown_ids:
        reasons.append("finding_cites_evidence_ids_outside_execution_plan")
    return reasons


def build_engine_assessment(
    findings: list[dict[str, Any]] | None,
    execution_plan: dict[str, Any] | None,
) -> dict[str, Any]:
    """Apply the execution plan as a non-bypassable decision-integrity gate."""

    finding_records = [finding for finding in (findings or []) if isinstance(finding, dict)]
    plan_records = [
        plan
        for plan in (execution_plan or {}).get("clauses") or []
        if isinstance(plan, dict) and plan.get("clause_id")
    ]
    plans_by_clause = {str(plan["clause_id"]): plan for plan in plan_records}
    accepted_findings: list[dict[str, Any]] = []
    rejected_findings: list[dict[str, Any]] = []
    accepted_indexes_by_clause: dict[str, list[int]] = defaultdict(list)
    rejected_indexes_by_clause: dict[str, list[int]] = defaultdict(list)

    for index, finding in enumerate(finding_records):
        clause_id = str(finding.get("clause_id") or "")
        plan = plans_by_clause.get(clause_id)
        reasons = ["missing_clause_execution_plan"] if plan is None else _rejection_reasons(finding, plan)
        if reasons:
            rejected_indexes_by_clause[clause_id].append(index)
            rejected_findings.append(
                {
                    "finding_index": index,
                    "clause_id": clause_id,
                    "status": finding.get("status"),
                    "reasons": reasons,
                    "finding": finding,
                }
            )
        else:
            accepted_indexes_by_clause[clause_id].append(index)
            accepted_findings.append(finding)

    clause_outcomes: list[dict[str, Any]] = []
    for plan in plan_records:
        clause_id = str(plan["clause_id"])
        accepted_indexes = accepted_indexes_by_clause.get(clause_id, [])
        rejected_indexes = rejected_indexes_by_clause.get(clause_id, [])
        accepted_statuses = [
            str(finding_records[index].get("status") or "")
            for index in accepted_indexes
        ]
        if any(status in FINAL_STATUSES for status in accepted_statuses):
            outcome = "final_judgement"
        elif any(status in BOUNDED_STATUSES for status in accepted_statuses):
            outcome = "bounded_observation"
        elif accepted_indexes:
            outcome = "non_judgement_record"
        elif rejected_indexes:
            outcome = "integrity_rejected"
        else:
            outcome = "not_executed"
        clause_outcomes.append(
            {
                "clause_id": clause_id,
                "disposition": plan.get("disposition"),
                "outcome": outcome,
                "accepted_finding_indexes": accepted_indexes,
                "rejected_finding_indexes": rejected_indexes,
                "evidence_ids": plan.get("evidence_ids") or [],
                "limitations": plan.get("limitations") or [],
            }
        )

    outcome_counts = Counter(outcome["outcome"] for outcome in clause_outcomes)
    accepted_status_counts = Counter(
        str(finding.get("status") or "unknown") for finding in accepted_findings
    )
    rejection_reason_counts = Counter(
        reason
        for rejected in rejected_findings
        for reason in rejected.get("reasons") or []
    )
    decision_summary = _decision_summary(
        accepted_findings,
        rejected_findings,
        clause_outcomes,
        plan_records,
    )
    return {
        "schema_version": "1.0",
        "valid": not rejected_findings,
        "accepted_findings": accepted_findings,
        "rejected_findings": rejected_findings,
        "clause_outcomes": clause_outcomes,
        "decision_summary": decision_summary,
        "summary": {
            "official_clause_count": len(plan_records),
            "input_finding_count": len(finding_records),
            "accepted_finding_count": len(accepted_findings),
            "rejected_finding_count": len(rejected_findings),
            "accepted_status_counts": dict(accepted_status_counts),
            "rejection_reason_counts": dict(rejection_reason_counts),
            "clause_outcome_counts": dict(outcome_counts),
            "final_judgement_clause_count": outcome_counts.get("final_judgement", 0),
            "bounded_observation_clause_count": outcome_counts.get("bounded_observation", 0),
            "decision_summary": decision_summary,
            "engine_note": (
                "Only accepted findings may contribute to scoring. AI and deterministic adapters "
                "must satisfy the same execution-plan, evidence, reference, and confidence rules."
            ),
        },
    }
