from __future__ import annotations

from typing import Any

from app.core.enums import AuditMode
from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


def _link_locations(link_check: dict[str, Any] | None, status: str | None = None) -> list[dict[str, Any]]:
    locations: list[dict[str, Any]] = []
    for link in (link_check or {}).get("links") or []:
        if not isinstance(link, dict) or (status and link.get("status") != status):
            continue
        for source_page in link.get("source_pages") or [None]:
            locations.append(
                {
                    "page_url": source_page,
                    "evidence_type": "passive_link_check",
                    "signal": "link_status",
                    "value": link.get("status"),
                    "source": "link_checker",
                    "metadata": {
                        "target_url": link.get("url"),
                        "http_status_code": link.get("http_status_code"),
                        "final_url": link.get("final_url"),
                        "error": link.get("error"),
                        "redirect_chain": link.get("redirect_chain") or [],
                    },
                }
            )
    return locations[:200]


def check(audit_result: dict[str, Any]) -> Finding:
    clause = get_clause_catalog().require("L07")
    link_check = audit_result.get("link_check") or {}
    summary = link_check.get("summary") or {}
    crawl = audit_result.get("crawl") or {}
    rendered_second_pass = ((audit_result.get("rendered_link_discovery") or {}).get("second_pass") or {})
    broken_count = int(summary.get("broken_count") or 0)
    unverified_count = int(summary.get("unverified_count") or 0)
    remaining_count = int(summary.get("remaining_count") or 0)
    checked_count = int(summary.get("checked_count") or 0)
    scope_truncated = bool(summary.get("limit_reached")) or int(summary.get("truncated_count") or 0) > 0
    supplemental_scope_exhausted = (
        not rendered_second_pass
        or (
            rendered_second_pass.get("status") == "completed"
            and int(rendered_second_pass.get("remaining_target_count") or 0) == 0
        )
    )
    crawl_exhausted = (
        crawl.get("status") == "completed"
        and crawl.get("stop_reason") == "queue_exhausted"
        and int(crawl.get("frontier_url_count") or 0) == 0
        and supplemental_scope_exhausted
    )

    if broken_count:
        status = "fail"
        confidence = 0.94
        evidence = (
            f"Passive link checking confirmed {broken_count} broken link(s) across "
            f"{checked_count} checked unique target(s)."
        )
        manual_reason = None
        locations = _link_locations(link_check, "broken")
    elif (
        link_check.get("status") == "completed"
        and checked_count > 0
        and unverified_count == 0
        and remaining_count == 0
        and not scope_truncated
        and crawl_exhausted
    ):
        status = "pass"
        confidence = 0.94
        evidence = (
            f"No broken links were found across all {checked_count} discovered unique link target(s) "
            "in the exhausted crawl scope."
        )
        manual_reason = None
        locations = _link_locations(link_check)
    elif checked_count > 0:
        status = "partial"
        confidence = 0.76
        evidence = (
            f"No confirmed broken links were found across {checked_count} checked target(s), but the result "
            f"is incomplete: unverified={unverified_count}, remaining={remaining_count}, "
            f"scope_truncated={'yes' if scope_truncated else 'no'}, "
            f"crawl_exhausted={'yes' if crawl_exhausted else 'no'}."
        )
        manual_reason = "The collected link evidence does not cover the complete discovered site scope."
        locations = _link_locations(link_check)
    else:
        status = "manual"
        confidence = 0.2
        evidence = "No completed passive link-check evidence was available."
        manual_reason = "Run the complete audit with passive link checking available."
        locations = []

    return Finding(
        clause_id="L07",
        domain=clause.domain.value,
        title=clause.title,
        status=status,
        severity=clause.severity.value,
        evidence=evidence,
        fix="Repair or remove confirmed broken destinations and maintain recurring link monitoring.",
        automatable=True,
        reference=clause.gigw_reference,
        method="rule",
        automation_level="automated",
        confidence=confidence,
        audit_mode=str(audit_result.get("audit_mode") or AuditMode.READINESS.value),
        manual_review_reason=manual_reason,
        evidence_locations=locations,
        metadata={
            "current_evidence_depth": "bounded_passive_link_status",
            "checked_count": checked_count,
            "broken_count": broken_count,
            "unverified_count": unverified_count,
            "remaining_count": remaining_count,
            "scope_truncated": scope_truncated,
            "crawl_exhausted": crawl_exhausted,
            "supplemental_scope_exhausted": supplemental_scope_exhausted,
        },
    )
