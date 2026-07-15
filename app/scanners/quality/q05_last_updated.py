from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    phrase_detected = bool(page.get("has_last_updated"))
    dates = list(page.get("last_updated_dates") or [])
    if dates:
        status = "pass"
        confidence = 0.94
        evidence = (
            f"A valid last-updated/reviewed date was detected on the homepage: "
            f"{dates[0].get('raw_date')} ({dates[0].get('normalized_date')})."
        )
        manual_review_reason = None
        evidence_depth = "validated_displayed_date"
    else:
        status = "partial"
        confidence = 0.72 if phrase_detected else 0.58
        evidence = (
            "Last-updated/reviewed wording was detected, but no valid displayed date could be parsed."
            if phrase_detected
            else "No last-updated/reviewed wording or valid date was detected in the collected homepage evidence."
        )
        manual_review_reason = (
            "A valid displayed last-updated/reviewed date has not been verified."
        )
        evidence_depth = "last_updated_phrase_screening"
    return Finding(
        clause_id="Q05",
        domain="quality",
        title="Last updated/reviewed date displayed on homepage",
        status=status,
        severity="major",
        evidence=evidence,
        fix="Display the last updated or reviewed date prominently on the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 5",
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        metadata={
            "current_evidence_depth": evidence_depth,
            "last_updated_phrase_detected": phrase_detected,
            "last_updated_dates": dates,
        },
    )
