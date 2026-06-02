from __future__ import annotations

from html import escape
from typing import Any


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
.status-partial, .status-manual { color: #b7791f; font-weight: 700; }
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


def _finding_row(finding: dict[str, Any]) -> str:
    status = str(finding.get("status", "unknown"))
    clause_label = str(finding.get("clause_id") or "")
    if finding.get("sub_check_id"):
        clause_label = f"{clause_label} / {finding.get('sub_check_id')}"
    return (
        "<tr>"
        f"<td>{_text(clause_label)}</td>"
        f"<td><span class=\"{_status_class(status)}\">{_text(status).upper()}</span></td>"
        f"<td>{_text(finding.get('severity')).upper()}</td>"
        f"<td>{_text(finding.get('title'))}</td>"
        f"<td>{_text(finding.get('evidence'))}</td>"
        f"<td>{_text(finding.get('fix'))}</td>"
        "</tr>"
    )


def _findings_table(findings: list[dict[str, Any]]) -> str:
    rows = "".join(_finding_row(finding) for finding in findings)
    return (
        "<table>"
        "<thead><tr>"
        "<th>Clause</th><th>Status</th><th>Severity</th><th>Check</th><th>Evidence</th><th>Fix</th>"
        "</tr></thead>"
        f"<tbody>{rows}</tbody>"
        "</table>"
    )


def build_html_report(json_report: dict[str, Any]) -> str:
    audit = json_report.get("audit", {})
    score = audit.get("score", {}) or {}
    findings_by_domain = json_report.get("findings_by_domain", {}) or {}
    catalog = audit.get("clause_catalog") or {}

    metrics = "".join(
        [
            _metric("Compliance score", f"{score.get('compliance_score', 0)}%"),
            _metric("Rating", score.get("rating", "Not scored")),
            _metric("Passed", score.get("passed", 0)),
            _metric("Critical failures", score.get("critical_failures", 0)),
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
        f'<div class="muted">Generated at: {_text(json_report.get("generated_at"))}</div>'
        f'<div class="muted">Clause catalog: {_text(catalog.get("guideline_version"))} '
        f'({_text(catalog.get("catalog_status"))})</div>'
        "</section>"
        f'<section class="metrics">{metrics}</section>'
        "<h2>Clause-wise Findings</h2>"
        f"{domain_html}"
        "</main>"
        "</body>"
        "</html>"
    )
