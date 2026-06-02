from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    status = page.get("domain_policy_status") or (
        "pass" if page.get("is_gov_in_domain") else "fail"
    )
    if status == "manual":
        evidence = (
            "Readiness mode: domain eligibility is reported as advisory. "
            f"URL audited: {page.get('final_url')}"
        )
        fix = (
            "For an official GIGW pre-audit, host the website on gov.in or nic.in. "
            "Eligible educational, research and academic institutions may use edu.in, res.in or ac.in."
        )
    elif status == "pass":
        evidence = f"Domain is eligible under GIGW policy: {page.get('final_url')}"
        fix = "No domain fix required."
    else:
        evidence = (
            "Domain is not eligible for official GIGW conformity as currently configured: "
            f"{page.get('final_url')}"
        )
        fix = (
            "Use gov.in or nic.in for government websites. Eligible educational, research and academic "
            "institutions may use edu.in, res.in or ac.in."
        )

    return Finding(
        clause_id="Q21",
        domain="quality",
        title="Website uses an eligible government domain",
        status=status,
        severity="critical",
        evidence=evidence,
        fix=fix,
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 21",
        confidence=0.95,
        metadata={"url_policy": page.get("url_policy", {})},
    )

