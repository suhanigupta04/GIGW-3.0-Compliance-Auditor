from __future__ import annotations

from html import escape
from typing import Any

from app.core.risk import enrich_finding_risk
from app.engine.official_summary import build_official_88_clause_audit_summary


REPORT_STYLE = """
body {
  margin: 0;
  font-family: Arial, Helvetica, sans-serif;
  color: #1f2933;
  background: #f6f8fb;
}
.page {
  max-width: 1120px;
  margin: 0 auto;
  padding: 32px;
}
.header {
  background: #ffffff;
  border: 1px solid #d9e2ec;
  padding: 24px;
  margin-bottom: 20px;
}
h1 {
  margin: 0 0 8px;
  font-size: 28px;
}
h2 {
  margin: 28px 0 12px;
  font-size: 20px;
}
.muted {
  color: #61758a;
  font-size: 13px;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 20px 0;
}
.metric {
  background: #ffffff;
  border: 1px solid #d9e2ec;
  padding: 16px;
}
.metric-value {
  font-size: 24px;
  font-weight: 700;
}
.metric-label {
  margin-top: 4px;
  color: #61758a;
  font-size: 12px;
  text-transform: uppercase;
}
table {
  width: 100%;
  border-collapse: collapse;
  background: #ffffff;
  border: 1px solid #d9e2ec;
}
th, td {
  padding: 10px 12px;
  border-bottom: 1px solid #e6edf5;
  text-align: left;
  vertical-align: top;
  font-size: 13px;
}
th {
  background: #edf2f7;
  font-size: 12px;
  text-transform: uppercase;
  color: #40566d;
}
.status-pass { color: #087f5b; font-weight: 700; }
.status-fail { color: #c92a2a; font-weight: 700; }
.status-partial, .status-manual { color: #57606a; font-weight: 700; }
.domain-title {
  margin-top: 24px;
  padding: 10px 12px;
  background: #26374a;
  color: #ffffff;
  font-weight: 700;
}
"""


def _text(value: Any) -> str:
    if value is None:
        return ""
    return escape(str(value))


def _status_class(status: str) -> str:
    return f"status-{escape(status.replace('_', '-'))}"


def _metric(label: str, value: Any) -> str:
    return (
        '<div class="metric">'
        f'<div class="metric-value">{_text(value)}</div>'
        f'<div class="metric-label">{_text(label)}</div>'
        "</div>"
    )


STATUS_PRIORITY = {
    "fail": 5,
    "pass": 4,
    "not_applicable": 3,
    "partial": 2,
    "manual": 1,
    "not_checked": 0,
    "error": -1,
}


def _clause_sort_key(clause_id: Any) -> tuple[int, int, str]:
    value = str(clause_id or "")
    prefix = value[:1].upper()
    domain_order = {"Q": 0, "A": 1, "S": 2, "L": 3}.get(prefix, 9)
    try:
        numeric = int(value[1:])
    except ValueError:
        numeric = 999
    return domain_order, numeric, value


def _best_finding_for_clause(findings: list[dict[str, Any]]) -> dict[str, Any]:
    return max(
        findings,
        key=lambda finding: (
            STATUS_PRIORITY.get(str(finding.get("status") or "").lower(), -2),
            float(finding.get("confidence") or 0),
        ),
    )


def _finding_row(finding: dict[str, Any]) -> str:
    finding = enrich_finding_risk(finding)
    status = str(finding.get("status", "unknown"))
    clause_label = str(finding.get("clause_id") or "")
    if finding.get("sub_check_id"):
        clause_label = f"{clause_label} / {finding.get('sub_check_id')}"
    locations = finding.get("evidence_locations") or []
    location_text = "; ".join(
        str(location.get("page_url") or location.get("evidence_type") or "")
        for location in locations[:3]
        if isinstance(location, dict)
    )
    return (
        "<tr>"
        f"<td>{_text(clause_label)}</td>"
        f"<td><span class=\"{_status_class(status)}\">{_text(status).upper()}</span></td>"
        f"<td>{_text(finding.get('observed_risk_label'))}</td>"
        f"<td>{_text(finding.get('title'))}</td>"
        f"<td>{_text(finding.get('evidence'))}</td>"
        f"<td>{_text(location_text)}</td>"
        f"<td>{_text(finding.get('fix'))}</td>"
        "</tr>"
    )


def _findings_table(findings: list[dict[str, Any]]) -> str:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        clause_id = str(finding.get("clause_id") or "UNKNOWN")
        grouped.setdefault(clause_id, []).append(finding)
    ordered_findings = [
        _best_finding_for_clause(grouped[clause_id])
        for clause_id in sorted(grouped, key=_clause_sort_key)
    ]
    rows = "".join(_finding_row(finding) for finding in ordered_findings)
    return (
        "<table>"
        "<thead><tr>"
        "<th>Clause</th><th>Status</th><th>Observed risk</th><th>Check</th><th>Evidence</th><th>Location</th><th>Fix</th>"
        "</tr></thead>"
        f"<tbody>{rows}</tbody>"
        "</table>"
    )


def _official_summary(json_report: dict[str, Any]) -> dict[str, Any]:
    existing = json_report.get("official_88_clause_audit")
    if isinstance(existing, dict) and existing:
        return existing
    ledger = json_report.get("audit_engine_ledger")
    if isinstance(ledger, dict) and ledger.get("rows"):
        return build_official_88_clause_audit_summary(
            ledger,
            (json_report.get("audit") or {}).get("score") or {},
        )
    return {}


def _official_clause_table(official: dict[str, Any]) -> str:
    rows = []
    for row in sorted(
        official.get("clause_rows") or [],
        key=lambda item: _clause_sort_key(item.get("clause_id") if isinstance(item, dict) else ""),
    ):
        if not isinstance(row, dict):
            continue
        result = str(
            row.get("assessment_label")
            or row.get("assessment_result")
            or "Not applicable"
        )
        rows.append(
            "<tr>"
            f"<td>{_text(row.get('clause_id'))}</td>"
            f"<td>{_text(row.get('domain'))}</td>"
            f"<td>{_text(result)}</td>"
            f"<td>{_text(row.get('assessment_basis'))}</td>"
            f"<td>{_text(row.get('assessment_confidence'))}</td>"
            f"<td>{_text(row.get('evidence_count', 0))}</td>"
            f"<td>{_text(row.get('title'))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table>"
        "<thead><tr>"
        "<th>Clause</th><th>Domain</th><th>Result</th><th>Evidence basis</th>"
        "<th>Confidence</th><th>Evidence</th><th>Title</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )


def build_html_report(json_report: dict[str, Any]) -> str:
    audit = json_report.get("audit", {})
    audit_profile = audit.get("audit_profile") or {}
    score = audit.get("score", {}) or {}
    summary = json_report.get("summary", {}) or {}
    coverage = summary.get("coverage", {}) or {}
    crawl_summary = summary.get("crawl", {}) or {}
    rendered_pages_summary = summary.get("rendered_pages", {}) or {}
    document_summary = summary.get("documents", {}) or {}
    link_summary = summary.get("links", {}) or {}
    accessibility_engine = summary.get("external_accessibility", {}) or {}
    execution_plan = summary.get("execution_plan", {}) or {}
    engine_decision_validation = summary.get("engine_decision_validation", {}) or {}
    engine_assessment = summary.get("engine_assessment", {}) or {}
    ai_task_plan = summary.get("ai_task_plan", {}) or {}
    ai_execution = summary.get("ai_execution", {}) or {}
    ai_layer_readiness = summary.get("ai_layer_readiness", {}) or {}
    ai_scoring_gate = summary.get("ai_scoring_gate", {}) or {}
    findings_by_domain = json_report.get("findings_by_domain", {}) or {}
    catalog = audit.get("clause_catalog") or {}
    official = _official_summary(json_report)
    public_score = official.get("complete_public_score", official.get("full_gigw_score"))
    public_score_label = f"{public_score}%" if public_score is not None else "No score"

    # The HTML report is the human-facing audit result. Detailed acquisition
    # diagnostics remain available in the JSON report and saved artifacts.
    metrics = "".join(
        [
            _metric("GIGW public pre-audit score", public_score_label),
            _metric(
                "Clauses assessed",
                f"{official.get('official_clause_count', score.get('catalog_clause_count', 88))} / "
                f"{official.get('official_clause_count', score.get('catalog_clause_count', 88))}",
            ),
            _metric("Passed clauses", official.get("assessment_pass_count", score.get("passed", 0))),
            _metric("Failed clauses", official.get("assessment_fail_count", score.get("failed", 0))),
            _metric("Not applicable", official.get("assessment_not_applicable_count", score.get("not_applicable", 0))),
            _metric("Pages crawled", crawl_summary.get("completed_pages", 0)),
            _metric("Crawl status", crawl_summary.get("status", "not_available")),
            _metric("Rendered target pages", rendered_pages_summary.get("unique_completed_page_count", 0)),
            _metric("Accessibility pages tested", accessibility_engine.get("completed_page_count", 0)),
            _metric("Accessibility violations", accessibility_engine.get("violation_count", 0)),
            _metric("Documents inspected", document_summary.get("fetched_count", 0)),
            _metric("Links checked", link_summary.get("checked_count", 0)),
            _metric("Broken links", link_summary.get("broken_count", 0)),
        ]
    )

    domain_sections = []
    for domain, findings in findings_by_domain.items():
        domain_sections.append(
            f'<div class="domain-title">{_text(domain).upper()}</div>'
            + _findings_table(list(findings))
        )
    domain_html = "".join(domain_sections)

    return (
        "<!doctype html>"
        '<html lang="en">'
        "<head>"
        '<meta charset="utf-8">'
        "<title>GIGW Audit Report</title>"
        f"<style>{REPORT_STYLE}</style>"
        "</head>"
        "<body>"
        '<main class="page">'
        '<section class="header">'
        "<h1>GIGW 3.0 Pre-Audit Report</h1>"
        f'<div class="muted">URL: {_text(audit.get("url"))}</div>'
        f'<div class="muted">Audit mode: {_text(audit.get("audit_mode"))}</div>'
        f'<div class="muted">Audit configuration: {_text(audit_profile.get("label") or audit_profile.get("profile_id"))}</div>'
        f'<div class="muted">Generated at: {_text(json_report.get("generated_at"))}</div>'
        f'<div class="muted">Clause catalog: {_text(catalog.get("guideline_version"))} '
        f'({_text(catalog.get("catalog_status"))})</div>'
        "</section>"
        f'<section class="metrics">{metrics}</section>'
        f'<p class="muted">{_text(official.get("plain_note") or score.get("rating_note"))}</p>'
        f'<p class="muted">{_text(crawl_summary.get("completeness_note"))}</p>'
        "<h2>Official 88-Clause Results</h2>"
        f"{_official_clause_table(official)}"
        "<h2>Clause-wise Findings</h2>"
        f"{domain_html}"
        "</main>"
        "</body>"
        "</html>"
    )
