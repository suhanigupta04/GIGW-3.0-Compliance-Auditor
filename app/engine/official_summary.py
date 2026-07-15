from __future__ import annotations

from collections import Counter
from typing import Any


def _plain_result(row: dict[str, Any]) -> str:
    statuses = {str(status) for status in row.get("accepted_statuses") or []}
    if "fail" in statuses:
        return "fail"
    if "pass" in statuses:
        return "pass"
    if "not_applicable" in statuses:
        return "not_applicable"
    if "partial" in statuses:
        return "evidence_collected_no_final_score"
    if row.get("rejected_finding_count"):
        return "engine_rejected"
    return "not_judged"


def _plain_reason(row: dict[str, Any]) -> str:
    result = _plain_result(row)
    if result in {"pass", "fail"}:
        return "Final judgement accepted by the audit engine."
    if result == "not_applicable":
        return "No applicable public website feature was observed for this clause."
    if result == "evidence_collected_no_final_score":
        return "Evidence was collected, but the checker cannot make a full official judgement for this clause yet."
    if result == "engine_rejected":
        reasons = ", ".join(row.get("rejection_reasons") or [])
        return f"Candidate finding was rejected by the engine integrity gate: {reasons or 'unknown reason'}."
    disposition = str(row.get("disposition") or "")
    if disposition == "backend_evidence_required":
        return "This clause needs backend or owner-provided evidence that cannot be collected from the public website alone."
    if disposition == "blocked_missing_evidence":
        channels = ", ".join(row.get("missing_evidence_channels") or [])
        return f"Required evidence was not collected in this run: {channels or 'unspecified evidence'}."
    if disposition == "limited_checker_coverage":
        return "Only partial public-site evidence is available; final pass/fail is intentionally blocked."
    if disposition == "blocked_checker_not_implemented":
        return "No checker is currently implemented for this clause."
    if row.get("execution_allowed"):
        return "The clause was executable, but no accepted final finding was produced."
    return "The clause was not judgeable from the collected evidence."


def _complete_assessment_result(row: dict[str, Any], plain_result: str) -> tuple[str, str, float]:
    """Return the reportable 88-clause public pre-audit outcome.

    The engine keeps strict accepted findings separately. This layer is the
    presentation/accounting policy for a complete public pre-audit score:
    direct failures remain failures, direct passes remain passes, and accepted
    feature-absent not-applicable findings count as pass for public website
    scoring. Backend/manual/not-implemented/partial evidence is accounted for
    but must not inflate the score.
    """

    if plain_result in {"pass", "fail"}:
        return plain_result, "Accepted evidence-based judgement", 1.0
    if plain_result == "not_applicable":
        return "pass", "No applicable feature observed in public website evidence", 0.9

    disposition = str(row.get("disposition") or "")
    if plain_result == "engine_rejected":
        return "not_tested", "Unsupported candidate was rejected by the evidence gate", 0.7
    if disposition == "backend_evidence_required":
        return "manual_required", "Requires backend or owner-provided evidence", 0.0
    if disposition == "blocked_checker_not_implemented":
        return "not_tested", "No implemented checker is available for this clause", 0.0
    if row.get("execution_allowed") or int(row.get("evidence_id_count") or 0) > 0:
        return "not_tested", "Collected evidence did not support a final pass/fail judgement", 0.0
    return "not_tested", "No public evidence channel was available in this run", 0.0


def _display_result(result: str) -> str:
    return {
        "pass": "Passed",
        "fail": "Failed",
        "not_applicable": "Passed",
        "manual_required": "Manual evidence required",
        "not_tested": "Not scored",
    }.get(result, "Not scored")


def build_official_88_clause_audit_summary(
    audit_engine_ledger: dict[str, Any] | None,
    score: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a plain 88-clause account for users and reports.

    This returns both strict engine judgement accounting and the complete
    public pre-audit score used by the dashboard.
    """

    rows = [
        row
        for row in (audit_engine_ledger or {}).get("rows") or []
        if isinstance(row, dict) and row.get("clause_id")
    ]
    score = score or {}
    clause_rows: list[dict[str, Any]] = []
    result_counts: Counter[str] = Counter()
    assessment_counts: Counter[str] = Counter()
    assessment_basis_counts: Counter[str] = Counter()
    not_judged_reason_counts: Counter[str] = Counter()

    for row in rows:
        result = _plain_result(row)
        reason = _plain_reason(row)
        assessment_result, assessment_basis, assessment_confidence = _complete_assessment_result(row, result)
        result_counts[result] += 1
        assessment_counts[assessment_result] += 1
        assessment_basis_counts[assessment_basis] += 1
        if result not in {"pass", "fail", "not_applicable"}:
            not_judged_reason_counts[reason] += 1
        clause_rows.append(
            {
                "clause_id": row.get("clause_id"),
                "domain": row.get("domain"),
                "title": row.get("title"),
                "method": row.get("primary_method"),
                "result": result,
                "assessment_result": assessment_result,
                "assessment_label": _display_result(assessment_result),
                "assessment_basis": assessment_basis,
                "assessment_confidence": assessment_confidence,
                "scored": result in {"pass", "fail"},
                "assessment_scored": assessment_result in {"pass", "fail"},
                "final_judgement": result in {"pass", "fail", "not_applicable"},
                "reason": reason,
                "evidence_count": row.get("evidence_id_count", 0),
                "missing_evidence": list(row.get("missing_evidence_channels") or []),
                "accepted_findings": row.get("accepted_finding_count", 0),
                "ai_ready": bool(row.get("ai_ready")),
            }
        )

    official_clause_count = len(rows) or int(score.get("catalog_clause_count") or 88)
    pass_count = result_counts["pass"]
    fail_count = result_counts["fail"]
    not_applicable_count = result_counts["not_applicable"]
    assessment_pass_count = assessment_counts["pass"]
    assessment_fail_count = assessment_counts["fail"]
    assessment_not_applicable_count = assessment_counts["not_applicable"]
    assessment_manual_required_count = assessment_counts["manual_required"]
    assessment_not_tested_count = assessment_counts["not_tested"]
    final_judged_count = pass_count + fail_count + not_applicable_count
    scored_count = pass_count + fail_count
    assessment_scored_count = assessment_pass_count + assessment_fail_count
    not_judged_count = max(official_clause_count - final_judged_count, 0)
    tested_score = (
        round((pass_count / scored_count) * 100)
        if scored_count
        else None
    )
    complete_public_score = (
        round((assessment_pass_count / assessment_scored_count) * 100)
        if assessment_scored_count
        else None
    )
    confirmed_pass_percent_of_all_clauses = (
        round((pass_count / official_clause_count) * 100, 2)
        if official_clause_count
        else 0.0
    )
    full_score_available = bool(official_clause_count > 0 and len(clause_rows) == official_clause_count)

    return {
        "schema_version": "1.0",
        "official_clause_count": official_clause_count,
        "pass_count": pass_count,
        "fail_count": fail_count,
        "not_applicable_count": not_applicable_count,
        "scored_pass_fail_clause_count": scored_count,
        "final_judged_clause_count": final_judged_count,
        "not_judged_clause_count": not_judged_count,
        "tested_clause_score": tested_score,
        "full_gigw_score": complete_public_score,
        "complete_public_score": complete_public_score,
        "full_score_available": full_score_available,
        "assessment_pass_count": assessment_pass_count,
        "assessment_fail_count": assessment_fail_count,
        "assessment_not_applicable_count": assessment_not_applicable_count,
        "assessment_manual_required_count": assessment_manual_required_count,
        "assessment_not_tested_count": assessment_not_tested_count,
        "assessment_scored_clause_count": assessment_scored_count,
        "assessment_coverage_percent": 100.0 if official_clause_count else 0.0,
        "judgement_coverage_percent": (
            round((final_judged_count / official_clause_count) * 100, 2)
            if official_clause_count
            else 0.0
        ),
        "confirmed_pass_percent_of_all_clauses": confirmed_pass_percent_of_all_clauses,
        "result_counts": dict(result_counts),
        "assessment_result_counts": dict(assessment_counts),
        "assessment_basis_counts": dict(assessment_basis_counts),
        "not_judged_reason_counts": dict(not_judged_reason_counts),
        "clause_rows": clause_rows,
        "plain_note": (
            "The score is calculated from public website evidence collected during this run. "
            "Accepted failures are counted as failed, accepted passes are counted as passed, "
            "and accepted feature-absent public checks are counted as passed. Backend/manual, "
            "unsupported, and partial evidence rows are accounted for but not counted as pass."
        ),
    }
