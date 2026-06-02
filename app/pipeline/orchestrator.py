from __future__ import annotations

from pathlib import Path

from app.core.enums import AuditMode
from app.crawler.fetch_page import fetch_page
from app.knowledge.clauses_loader import get_clause_catalog
from app.reports.html_report import build_html_report
from app.reports.json_report import build_json_report
from app.reports.writer import safe_report_stem, write_reports
from app.scanners.gigw_scanner import run_full_audit


def run_audit_for_url(
    url: str,
    audit_mode: AuditMode = AuditMode.READINESS,
    output_dir: str | Path | None = None,
) -> dict:
    """Run the current crawl -> scan pipeline for a single URL.

    This is intentionally small for the foundation reset. Week 2 can expand this
    into multi-page crawling, parallel scanner execution, persistence, and report
    generation without changing the UI contract.
    """

    page_data = fetch_page(url, audit_mode=audit_mode)
    result = run_full_audit(page_data)
    result["audit_mode"] = audit_mode.value
    result["clause_catalog"] = get_clause_catalog().metadata
    if page_data.get("url_policy"):
        result["url_policy"] = page_data["url_policy"]
    json_report = build_json_report(result)
    result["reports"] = {
        "json": json_report,
        "html": build_html_report(json_report),
    }
    if output_dir:
        written_reports = write_reports(
            result["reports"],
            output_dir,
            report_stem=safe_report_stem(result.get("url") or url),
        )
        result["report_files"] = written_reports.to_dict()
    return result
