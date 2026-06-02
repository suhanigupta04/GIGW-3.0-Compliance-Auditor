from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    status = "pass" if page.get("is_https") else "fail"
    return Finding(
        clause_id="S02",
        sub_check_id="S02.https_hsts",
        check_key="https_hsts_present",
        domain="cybersecurity",
        title="Hosting security: HTTPS/HSTS transport protection",
        status=status,
        severity="critical",
        evidence=(
            f"Final URL uses HTTPS: {page.get('final_url')}"
            if status == "pass"
            else f"Website NOT served over HTTPS: {page.get('final_url')}. All data is transmitted insecurely."
        ),
        fix="Obtain an SSL/TLS certificate and enforce HTTPS with HSTS. Redirect all HTTP to HTTPS.",
        automatable=True,
        reference="GIGW 3.0 Cybersecurity Guideline 2",
        method="security_passive",
        automation_level="automated",
        metadata={
            "official_clause_scope": "Hosting environment security",
            "source_requirement": "Disable HTTP and enforce HTTPS & HSTS.",
        },
    )
