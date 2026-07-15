from __future__ import annotations

from typing import Any

from app.core.risk import enrich_finding_risk


_STATUS_LABELS = {
    "pass": "PASS",
    "fail": "FAIL",
    "partial": "EVIDENCE OBSERVED",
    "manual": "CHECK SEPARATELY",
    "not_checked": "NOT CHECKED",
    "not_applicable": "NOT APPLICABLE",
    "error": "AUDIT ERROR",
}


def finding_display_label(finding: dict[str, Any]) -> str:
    """Return a dashboard-safe finding label.

    The label must not make non-final observations look like confirmed
    failures.
    """

    enriched = enrich_finding_risk(finding)
    status = str(enriched.get("status") or "unknown").lower()
    status_label = _STATUS_LABELS.get(status, status.replace("_", " ").upper())
    clause_id = str(enriched.get("clause_id") or "UNKNOWN")
    title = str(enriched.get("title") or "Untitled finding")

    if enriched.get("is_observed_failure"):
        risk_label = str(enriched.get("observed_risk_label") or "Observed failure").upper()
        return f"{status_label} - {risk_label} [{clause_id}] {title}"

    return f"{status_label} [{clause_id}] {title}"


def finding_detail_rows(finding: dict[str, Any]) -> dict[str, str]:
    enriched = enrich_finding_risk(finding)
    return {
        "Status": str(enriched.get("status") or "unknown").upper(),
        "Observed risk": str(enriched.get("observed_risk_label") or "Unknown"),
        "Evidence": str(enriched.get("evidence") or ""),
        "Fix": str(enriched.get("fix") or ""),
        "Reference": str(enriched.get("reference") or ""),
    }


def evidence_rows_for_finding(
    finding: dict[str, Any],
    evidence_graph: dict[str, Any] | None,
    max_rows: int = 10,
) -> list[dict[str, Any]]:
    if not evidence_graph:
        return []
    clause_id = str(finding.get("clause_id") or "")
    evidence_items = {
        str(item.get("evidence_id")): item
        for item in evidence_graph.get("evidence_items") or []
        if isinstance(item, dict) and item.get("evidence_id")
    }
    clause_link = next(
        (
            link
            for link in evidence_graph.get("clause_evidence_links") or []
            if isinstance(link, dict) and str(link.get("clause_id")) == clause_id
        ),
        None,
    )
    if not clause_link:
        return []

    rows: list[dict[str, Any]] = []
    for evidence_id in (clause_link.get("evidence_ids") or [])[:max_rows]:
        item = evidence_items.get(str(evidence_id))
        if not item:
            continue
        rows.append(
            {
                "Evidence ID": item.get("evidence_id"),
                "Type": item.get("evidence_type"),
                "Layer": item.get("source_layer"),
                "Page": item.get("page_url"),
                "Key": item.get("key"),
                "Summary": item.get("summary"),
                "Confidence": item.get("confidence"),
            }
        )
    return rows
