from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.scanners.accessibility_engine_checks import (
    merge_accessibility_engine_findings,
    run_accessibility_engine_checks,
)
from app.scanners.browser_checks import merge_browser_findings, run_browser_evidence_checks
from app.scanners.evidence_checks import merge_acquired_evidence_findings, run_acquired_evidence_checks


def _crawl_scope_exhausted(audit_result: dict[str, Any]) -> bool:
    crawl = audit_result.get("crawl") or {}
    rendered_second_pass = ((audit_result.get("rendered_link_discovery") or {}).get("second_pass") or {})
    supplemental_scope_exhausted = (
        not rendered_second_pass
        or (
            rendered_second_pass.get("status") == "completed"
            and int(rendered_second_pass.get("remaining_target_count") or 0) == 0
        )
    )
    return bool(
        crawl.get("status") == "completed"
        and crawl.get("stop_reason") == "queue_exhausted"
        and int(crawl.get("frontier_url_count") or 0) == 0
        and supplemental_scope_exhausted
    )


def _completed_crawl_page_count(audit_result: dict[str, Any]) -> int:
    return sum(
        1
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    )


def _browser_evidence_with_scope(
    browser_evidence: dict[str, Any] | None,
    audit_result: dict[str, Any],
) -> dict[str, Any] | None:
    if not isinstance(browser_evidence, dict):
        return browser_evidence
    annotated = dict(browser_evidence)
    summary = dict(annotated.get("summary") or {})
    completed_page_count = _completed_crawl_page_count(audit_result)
    unique_rendered_page_count = int(summary.get("unique_rendered_page_count") or 0)
    all_completed_rendered = bool(
        completed_page_count > 0
        and unique_rendered_page_count >= completed_page_count
    )
    summary.update(
        {
            "completed_crawl_page_count": completed_page_count,
            "crawl_scope_exhausted": _crawl_scope_exhausted(audit_result),
            "all_completed_crawl_pages_rendered": all_completed_rendered,
        }
    )
    annotated["summary"] = summary
    return annotated


@dataclass(frozen=True)
class ClauseExecutionTrace:
    schema_version: str = "1.0"
    seed_finding_count: int = 0
    executed_layers: list[dict[str, Any]] = field(default_factory=list)
    skipped_layers: list[dict[str, Any]] = field(default_factory=list)
    final_finding_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "seed_finding_count": self.seed_finding_count,
            "executed_layers": self.executed_layers,
            "skipped_layers": self.skipped_layers,
            "final_finding_count": self.final_finding_count,
            "execution_note": (
                "This trace records the concrete adapter layers executed for this audit run. "
                "It is separate from the 88-clause execution plan, which controls whether each "
                "finding is allowed to become a bounded observation or final judgement."
            ),
        }


def run_current_clause_executors(
    audit_result: dict[str, Any],
    *,
    seed_findings: list[dict[str, Any]] | None = None,
    audit_mode: str | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run the currently implemented clause adapters through one concrete path."""

    scoped_browser_evidence = _browser_evidence_with_scope(
        audit_result.get("browser_evidence"),
        audit_result,
    )
    if scoped_browser_evidence is not audit_result.get("browser_evidence"):
        audit_result = {**audit_result, "browser_evidence": scoped_browser_evidence}

    findings = list(seed_findings or [])
    executed_layers: list[dict[str, Any]] = []
    skipped_layers: list[dict[str, Any]] = []

    acquired_findings = run_acquired_evidence_checks(audit_result)
    findings = merge_acquired_evidence_findings(findings, acquired_findings)
    executed_layers.append(
        {
            "layer": "acquired_evidence",
            "input": "audit_result",
            "produced_finding_count": len(acquired_findings),
            "produced_clause_ids": sorted({finding.clause_id for finding in acquired_findings}),
        }
    )

    browser_evidence = audit_result.get("browser_evidence")
    if browser_evidence:
        browser_findings = run_browser_evidence_checks(browser_evidence)
        findings = merge_browser_findings(
            findings,
            browser_findings,
            audit_mode=audit_mode,
        )
        executed_layers.append(
            {
                "layer": "browser_evidence",
                "input": "browser_evidence",
                "produced_finding_count": len(browser_findings),
                "produced_clause_ids": sorted({finding.clause_id for finding in browser_findings}),
            }
        )
    else:
        skipped_layers.append(
            {
                "layer": "browser_evidence",
                "reason": "missing_input",
                "missing_input": "browser_evidence",
            }
        )

    external_accessibility = audit_result.get("external_accessibility_analyses")
    if external_accessibility:
        accessibility_findings = run_accessibility_engine_checks(external_accessibility)
        findings = merge_accessibility_engine_findings(
            findings,
            accessibility_findings,
            audit_mode=audit_mode,
        )
        executed_layers.append(
            {
                "layer": "accessibility_engine",
                "input": "external_accessibility_analyses",
                "produced_finding_count": len(accessibility_findings),
                "produced_clause_ids": sorted({finding.clause_id for finding in accessibility_findings}),
            }
        )
    else:
        skipped_layers.append(
            {
                "layer": "accessibility_engine",
                "reason": "missing_input",
                "missing_input": "external_accessibility_analyses",
            }
        )

    trace = ClauseExecutionTrace(
        seed_finding_count=len(seed_findings or []),
        executed_layers=executed_layers,
        skipped_layers=skipped_layers,
        final_finding_count=len(findings),
    )
    return findings, trace.to_dict()
