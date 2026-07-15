from __future__ import annotations

from typing import Any

from app.core.enums import AuditMode
from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


def _header_locations(headers: dict[str, Any]) -> list[dict[str, Any]]:
    locations: list[dict[str, Any]] = []
    for page in headers.get("pages") or []:
        if not isinstance(page, dict):
            continue
        locations.append(
            {
                "page_url": page.get("page_url"),
                "evidence_type": "passive_security_headers",
                "signal": "security_headers",
                "value": {
                    "present": sorted((page.get("present") or {}).keys()),
                    "missing": page.get("missing") or [],
                },
                "source": "security_header_collector",
            }
        )
    return locations[:100]


def check(audit_result: dict[str, Any]) -> Finding:
    clause = get_clause_catalog().require("S02")
    crawl = audit_result.get("crawl") or {}
    completed_pages = [
        page
        for page in crawl.get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    ]
    first_page_url = ""
    if completed_pages:
        first_page_url = str(
            completed_pages[0].get("final_url")
            or completed_pages[0].get("requested_url")
            or ""
        )
    final_url = str(
        audit_result.get("final_url")
        or audit_result.get("url")
        or crawl.get("final_url")
        or crawl.get("requested_url")
        or first_page_url
        or ""
    )
    security = audit_result.get("security_evidence") or {}
    tls = security.get("tls") or {}
    headers = security.get("headers") or {}
    header_summary = headers.get("summary") or {}
    checked_pages = int(headers.get("checked_page_count") or 0)
    all_pages_hsts = bool(header_summary.get("all_pages_hsts"))
    all_pages_csp = bool(header_summary.get("all_pages_csp"))
    is_https = final_url.lower().startswith("https://")
    tls_completed = tls.get("status") == "completed"
    tls_version = tls.get("tls_version")
    locations = _header_locations(headers)
    if tls:
        locations.append(
            {
                "page_url": final_url or None,
                "evidence_type": "passive_tls_probe",
                "signal": "tls_metadata",
                "value": tls.get("status"),
                "source": "tls_probe",
                "metadata": tls,
            }
        )
    if final_url and not locations:
        locations.append(
            {
                "page_url": final_url,
                "evidence_type": "passive_security_scope",
                "signal": "final_url_scheme",
                "value": {"is_https": is_https, "tls_status": tls.get("status")},
                "source": "passive_security_check",
            }
        )

    if not final_url:
        status = "manual"
        confidence = 0.2
        evidence = "No completed final URL was available for passive hosting-security assessment."
        manual_reason = "The public website could not be acquired, so transport and hosting-security evidence is unavailable."
    elif not is_https:
        status = "fail"
        confidence = 0.99
        evidence = "The audited final URL is served over HTTP, contradicting the clause's explicit HTTPS requirement."
        manual_reason = None
    elif tls_completed and all_pages_hsts:
        status = "partial"
        confidence = 0.86
        evidence = (
            f"Public passive evidence confirmed HTTPS, {tls_version or 'a negotiated TLS protocol'}, a certificate, "
            f"and HSTS on all {checked_pages} checked page(s). Full hosting confidentiality, integrity, availability, "
            "DR, hardening, monitoring and access-control evidence remains backend-audit scope."
        )
        manual_reason = "Public passive evidence cannot prove the full hosting-environment CIA controls required by S02."
    elif tls_completed:
        status = "partial"
        confidence = 0.78
        evidence = (
            f"HTTPS and {tls_version or 'TLS'} were observed, but HSTS was not present on all "
            f"{checked_pages} checked page(s). Full hosting CIA controls also remain unverified."
        )
        manual_reason = "HSTS coverage is incomplete and backend hosting-control evidence is not publicly collectable."
    else:
        status = "partial"
        confidence = 0.55
        evidence = (
            "The final URL uses HTTPS, but the passive TLS probe did not complete successfully. "
            "No conclusion is made about the full hosting CIA controls."
        )
        manual_reason = "TLS evidence is incomplete and full hosting controls require backend/security-audit evidence."

    return Finding(
        clause_id="S02",
        sub_check_id="S02.passive_hosting_security",
        check_key="passive_hosting_security",
        domain=clause.domain.value,
        title=clause.title,
        status=status,
        severity=clause.severity.value,
        evidence=evidence,
        fix=(
            "Enforce HTTPS and HSTS consistently, use valid modern TLS configuration, and maintain auditable "
            "hosting hardening, access control, monitoring, backup, BCP and disaster-recovery controls."
        ),
        automatable=True,
        reference=clause.gigw_reference,
        method="security_passive",
        automation_level="external_tool",
        confidence=confidence,
        audit_mode=str(audit_result.get("audit_mode") or AuditMode.READINESS.value),
        manual_review_reason=manual_reason,
        evidence_locations=locations,
        metadata={
            "current_evidence_depth": "passive_public_host_security",
            "is_https": is_https,
            "tls_status": tls.get("status"),
            "tls_version": tls_version,
            "checked_header_page_count": checked_pages,
            "all_pages_hsts": all_pages_hsts,
            "all_pages_csp": all_pages_csp,
            "backend_hosting_controls_verified": False,
        },
    )
