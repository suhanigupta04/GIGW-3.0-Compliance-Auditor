from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    status = "pass" if page.get("has_last_updated") else "fail"
    return Finding(
        clause_id="Q05",
        domain="quality",
        title="Last updated/reviewed date displayed on homepage",
        status=status,
        severity="major",
        evidence=(
            "Last updated date found on page."
            if status == "pass"
            else "No 'last updated', 'last reviewed' or 'updated on' text found on page."
        ),
        fix="Display the last updated or reviewed date prominently on the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 5",
        confidence=0.9,
    )

