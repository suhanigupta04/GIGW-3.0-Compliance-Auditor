from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    missing = page.get("images_missing_alt", 0)
    empty = page.get("images_empty_alt", 0)
    total = page.get("image_count", 0)

    if missing == 0 and total > 0:
        status = "partial"
        evidence = f"All {total} images have alt attributes. Meaningfulness of alt text still requires VLM or semantic review."
    elif missing > 0:
        status = "fail"
        evidence = f"{missing} of {total} images are missing alt attribute entirely."
    else:
        status = "partial"
        evidence = (
            "No HTML img elements were observed in the collected scope. Other non-text content "
            "types and unvisited pages still require evaluation."
        )

    return Finding(
        clause_id="A01",
        domain="accessibility",
        title="All non-text content has text alternative (WCAG 1.1.1)",
        status=status,
        severity="critical",
        evidence=evidence,
        fix="Add descriptive alt text to all non-decorative images. Use empty alt='' for decorative images.",
        automatable=True,
        reference="WCAG 2.1 - 1.1.1",
        manual_review_reason=(
            "Current implementation verifies alt attribute presence only; non-text alternative quality is pending."
            if status == "partial"
            else None
        ),
        metadata={
            "current_evidence_depth": "attribute_presence_only",
            "image_count": total,
            "images_missing_alt": missing,
            "images_empty_alt": empty,
        },
    )
