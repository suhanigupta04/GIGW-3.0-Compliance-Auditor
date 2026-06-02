from __future__ import annotations

from app.scanners.base import Finding


def check(page: dict) -> Finding:
    missing = page.get("images_missing_alt", 0)
    empty = page.get("images_empty_alt", 0)
    total = page.get("image_count", 0)

    if missing == 0 and total > 0:
        status = "pass"
        evidence = f"All {total} images have alt attributes. Note: quality of alt text requires VLM check."
    elif missing > 0:
        status = "fail"
        evidence = f"{missing} of {total} images are missing alt attribute entirely."
    else:
        status = "pass"
        evidence = f"Alt attributes present on all images. {empty} use empty alt (decorative)."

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
    )

