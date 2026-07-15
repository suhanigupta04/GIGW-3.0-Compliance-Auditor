from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    headers = {str(key).lower(): value for key, value in (page.get("headers") or {}).items()}
    is_https = bool(page.get("is_https"))
    has_hsts = bool(headers.get("strict-transport-security"))
    if is_https and has_hsts:
        status = "pass"
        evidence = f"Final URL uses HTTPS and Strict-Transport-Security is present: {page.get('final_url')}"
    elif is_https:
        status = "partial"
        evidence = f"Final URL uses HTTPS, but Strict-Transport-Security was not observed: {page.get('final_url')}"
    else:
        status = "fail"
        evidence = f"Website NOT served over HTTPS: {page.get('final_url')}. All data is transmitted insecurely."

    return Finding(
        clause_id="S02",
        sub_check_id="S02.https_hsts",
        check_key="https_hsts_present",
        domain="cybersecurity",
        title="Hosting security: HTTPS/HSTS transport protection",
        status=status,
        severity="critical",
        evidence=evidence,
        fix="Obtain an SSL/TLS certificate and enforce HTTPS with HSTS. Redirect all HTTP to HTTPS.",
        automatable=True,
        reference="GIGW 3.0 Cybersecurity Guideline 2",
        method="security_passive",
        automation_level="automated",
        manual_review_reason=(
            "Current evidence proves HTTPS transport but not HSTS enforcement."
            if status == "partial"
            else None
        ),
        metadata={
            "official_clause_scope": "Hosting environment security",
            "source_requirement": "Disable HTTP and enforce HTTPS & HSTS.",
            "observed_security_headers": headers,
        },
    )
