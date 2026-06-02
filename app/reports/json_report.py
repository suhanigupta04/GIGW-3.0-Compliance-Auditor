from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any


REPORT_SCHEMA_VERSION = "1.0"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _count_by(findings: list[dict], key: str) -> dict[str, int]:
    return dict(Counter(str(finding.get(key, "unknown")) for finding in findings))


def _group_findings_by_domain(findings: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for finding in findings:
        grouped[str(finding.get("domain", "unknown"))].append(finding)
    return dict(grouped)


def build_json_report(audit_result: dict[str, Any]) -> dict[str, Any]:
    findings = list(audit_result.get("findings", []))
    score = audit_result.get("score", {})

    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "audit": {
            "status": audit_result.get("status"),
            "url": audit_result.get("url"),
            "audit_mode": audit_result.get("audit_mode"),
            "score": score,
            "url_policy": audit_result.get("url_policy"),
            "clause_catalog": audit_result.get("clause_catalog"),
        },
        "summary": {
            "total_findings": len(findings),
            "by_domain": _count_by(findings, "domain"),
            "by_status": _count_by(findings, "status"),
            "by_severity": _count_by(findings, "severity"),
            "manual_review_required": [
                finding
                for finding in findings
                if finding.get("status") == "manual"
                or finding.get("manual_review_reason")
            ],
            "critical_failures": [
                finding
                for finding in findings
                if finding.get("status") == "fail"
                and finding.get("severity") == "critical"
            ],
        },
        "findings_by_domain": _group_findings_by_domain(findings),
        "findings": findings,
    }

