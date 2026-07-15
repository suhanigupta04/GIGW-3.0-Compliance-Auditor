from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class AccessibilityCheck:
    check_id: str
    title: str
    status: str
    severity: str
    evidence: str
    evidence_key: str
    confidence: float
    related_wcag: list[str] = field(default_factory=list)
    related_gigw_clauses: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "title": self.title,
            "status": self.status,
            "severity": self.severity,
            "evidence": self.evidence,
            "evidence_key": self.evidence_key,
            "confidence": self.confidence,
            "related_wcag": self.related_wcag,
            "related_gigw_clauses": self.related_gigw_clauses,
            "metadata": self.metadata,
        }


def _status_from_counts(fail_count: int, warning_count: int, not_checked_count: int) -> str:
    if fail_count:
        return "fail"
    if warning_count:
        return "partial"
    if not_checked_count:
        return "partial"
    return "pass"


def _has_main_landmark(landmarks: list[dict[str, Any]]) -> bool:
    return any(
        str(landmark.get("tag") or "").lower() == "main"
        or str(landmark.get("role") or "").lower() == "main"
        for landmark in landmarks
    )


def _heading_level_skips(headings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    skips: list[dict[str, Any]] = []
    previous_level: int | None = None
    for heading in headings:
        try:
            level = int(heading.get("level"))
        except (TypeError, ValueError):
            continue
        if previous_level is not None and level > previous_level + 1:
            skips.append(
                {
                    "from_level": previous_level,
                    "to_level": level,
                    "text": heading.get("text"),
                }
            )
        previous_level = level
    return skips


def _check_document_language(rendered: dict[str, Any]) -> AccessibilityCheck:
    language = rendered.get("language") or (rendered.get("dom_summary") or {}).get("document_language")
    if language:
        return AccessibilityCheck(
            check_id="RA01",
            title="Rendered document language is declared",
            status="pass",
            severity="major",
            evidence=f"Rendered document language is '{language}'.",
            evidence_key="render.dom_summary.document_language",
            confidence=0.95,
            related_wcag=["3.1.1"],
            related_gigw_clauses=["A38"],
            metadata={"language": language},
        )
    return AccessibilityCheck(
        check_id="RA01",
        title="Rendered document language is declared",
        status="fail",
        severity="major",
        evidence="Rendered DOM did not expose a document language.",
        evidence_key="render.dom_summary.document_language",
        confidence=0.9,
        related_wcag=["3.1.1"],
        related_gigw_clauses=["A38"],
    )


def _check_heading_structure(rendered: dict[str, Any]) -> list[AccessibilityCheck]:
    headings = list(rendered.get("headings") or [])
    h1_count = sum(1 for heading in headings if heading.get("level") == 1)
    checks: list[AccessibilityCheck] = []
    if h1_count == 0:
        checks.append(
            AccessibilityCheck(
                check_id="RA02",
                title="Rendered page has an H1 heading",
                status="warning",
                severity="major",
                evidence="No rendered H1 heading was found.",
                evidence_key="render.headings",
                confidence=0.9,
                related_wcag=["1.3.1", "2.4.6"],
                related_gigw_clauses=["A07", "A32"],
                metadata={"heading_count": len(headings), "h1_count": h1_count},
            )
        )
    elif h1_count > 1:
        checks.append(
            AccessibilityCheck(
                check_id="RA02",
                title="Rendered page has a clear H1 heading",
                status="warning",
                severity="minor",
                evidence=f"{h1_count} rendered H1 headings were found.",
                evidence_key="render.headings",
                confidence=0.85,
                related_wcag=["1.3.1", "2.4.6"],
                related_gigw_clauses=["A07", "A32"],
                metadata={"heading_count": len(headings), "h1_count": h1_count},
            )
        )
    else:
        checks.append(
            AccessibilityCheck(
                check_id="RA02",
                title="Rendered page has a clear H1 heading",
                status="pass",
                severity="major",
                evidence="Exactly one rendered H1 heading was found.",
                evidence_key="render.headings",
                confidence=0.9,
                related_wcag=["1.3.1", "2.4.6"],
                related_gigw_clauses=["A07", "A32"],
                metadata={"heading_count": len(headings), "h1_count": h1_count},
            )
        )

    skips = _heading_level_skips(headings)
    checks.append(
        AccessibilityCheck(
            check_id="RA03",
            title="Rendered heading levels do not skip structure",
            status="warning" if skips else "pass",
            severity="major" if skips else "minor",
            evidence=(
                f"{len(skips)} rendered heading level skip(s) found."
                if skips
                else "No rendered heading level skips were found."
            ),
            evidence_key="render.headings",
            confidence=0.85,
            related_wcag=["1.3.1", "2.4.6"],
            related_gigw_clauses=["A07", "A32"],
            metadata={"skips": skips},
        )
    )
    return checks


def _check_landmarks(rendered: dict[str, Any]) -> AccessibilityCheck:
    landmarks = list(rendered.get("landmarks") or [])
    if _has_main_landmark(landmarks):
        return AccessibilityCheck(
            check_id="RA04",
            title="Rendered page exposes a main landmark",
            status="pass",
            severity="major",
            evidence="A rendered main landmark was found.",
            evidence_key="render.landmarks",
            confidence=0.9,
            related_wcag=["1.3.1"],
            related_gigw_clauses=["A07"],
            metadata={"landmark_count": len(landmarks)},
        )
    return AccessibilityCheck(
        check_id="RA04",
        title="Rendered page exposes a main landmark",
        status="warning",
        severity="major",
        evidence="No rendered main landmark was found.",
        evidence_key="render.landmarks",
        confidence=0.85,
        related_wcag=["1.3.1"],
        related_gigw_clauses=["A07"],
        metadata={"landmark_count": len(landmarks)},
    )


def _check_forms(rendered: dict[str, Any]) -> AccessibilityCheck:
    forms = list(rendered.get("forms") or [])
    unlabeled_count = sum(int(form.get("unlabeled_control_count") or 0) for form in forms)
    if unlabeled_count:
        return AccessibilityCheck(
            check_id="RA05",
            title="Rendered form controls have accessible labels",
            status="fail",
            severity="critical",
            evidence=f"{unlabeled_count} rendered form control(s) lack accessible labels.",
            evidence_key="render.forms",
            confidence=0.9,
            related_wcag=["1.3.1", "3.3.2", "4.1.2"],
            related_gigw_clauses=["A07", "A45", "A49"],
            metadata={"form_count": len(forms), "unlabeled_control_count": unlabeled_count},
        )
    return AccessibilityCheck(
        check_id="RA05",
        title="Rendered form controls have accessible labels",
        status="pass",
        severity="critical",
        evidence="No unlabeled rendered form controls were found.",
        evidence_key="render.forms",
        confidence=0.85 if forms else 0.75,
        related_wcag=["1.3.1", "3.3.2", "4.1.2"],
        related_gigw_clauses=["A07", "A45", "A49"],
        metadata={"form_count": len(forms), "unlabeled_control_count": unlabeled_count},
    )


def _check_buttons(rendered: dict[str, Any]) -> AccessibilityCheck:
    buttons = list(rendered.get("buttons") or [])
    unnamed_buttons = [
        button
        for button in buttons
        if not str(button.get("text") or button.get("aria_label") or "").strip()
    ]
    if unnamed_buttons:
        return AccessibilityCheck(
            check_id="RA06",
            title="Rendered buttons have accessible names",
            status="fail",
            severity="critical",
            evidence=f"{len(unnamed_buttons)} rendered button(s) lack accessible names.",
            evidence_key="render.buttons",
            confidence=0.9,
            related_wcag=["4.1.2", "2.4.6"],
            related_gigw_clauses=["A32", "A49"],
            metadata={"button_count": len(buttons), "unnamed_count": len(unnamed_buttons)},
        )
    return AccessibilityCheck(
        check_id="RA06",
        title="Rendered buttons have accessible names",
        status="pass",
        severity="critical",
        evidence="No unnamed rendered buttons were found.",
        evidence_key="render.buttons",
        confidence=0.85 if buttons else 0.75,
        related_wcag=["4.1.2", "2.4.6"],
        related_gigw_clauses=["A32", "A49"],
        metadata={"button_count": len(buttons), "unnamed_count": 0},
    )


def _check_images(rendered: dict[str, Any]) -> AccessibilityCheck:
    images = list(rendered.get("images") or [])
    missing_alt = [
        image
        for image in images
        if image.get("alt") is None
    ]
    empty_alt = [image for image in images if image.get("alt") == ""]
    if missing_alt:
        return AccessibilityCheck(
            check_id="RA07",
            title="Rendered images expose an alt attribute",
            status="fail",
            severity="critical",
            evidence=f"{len(missing_alt)} rendered image(s) have no alt attribute.",
            evidence_key="render.images",
            confidence=0.95,
            related_wcag=["1.1.1"],
            related_gigw_clauses=["A01"],
            metadata={
                "image_count": len(images),
                "missing_alt_count": len(missing_alt),
                "empty_alt_count": len(empty_alt),
            },
        )
    if empty_alt:
        return AccessibilityCheck(
            check_id="RA07",
            title="Rendered images expose alt text or decorative intent",
            status="warning",
            severity="major",
            evidence=(
                f"{len(empty_alt)} rendered image(s) use an empty alt attribute. "
                "This is valid for decorative images but requires contextual verification."
            ),
            evidence_key="render.images",
            confidence=0.75,
            related_wcag=["1.1.1"],
            related_gigw_clauses=["A01"],
            metadata={
                "image_count": len(images),
                "missing_alt_count": 0,
                "empty_alt_count": len(empty_alt),
            },
        )
    return AccessibilityCheck(
        check_id="RA07",
        title="Rendered images expose alt text or decorative intent",
        status="pass",
        severity="critical",
        evidence="No rendered images with missing alt attributes or empty alt text were found.",
        evidence_key="render.images",
        confidence=0.8 if images else 0.7,
        related_wcag=["1.1.1"],
        related_gigw_clauses=["A01"],
        metadata={"image_count": len(images), "missing_alt_count": 0, "empty_alt_count": 0},
    )


def _check_runtime_errors(rendered: dict[str, Any]) -> AccessibilityCheck:
    page_errors = list(rendered.get("page_errors") or [])
    console_errors = [
        message
        for message in (rendered.get("console_messages") or [])
        if str(message.get("type") or "").lower() == "error"
    ]
    if page_errors or console_errors:
        return AccessibilityCheck(
            check_id="RA08",
            title="Rendered page has no browser runtime errors",
            status="warning",
            severity="major",
            evidence=(
                f"{len(page_errors)} page error(s) and {len(console_errors)} console error(s) were observed."
            ),
            evidence_key="render.console",
            confidence=0.8,
            related_wcag=[],
            related_gigw_clauses=["L06"],
            metadata={"page_error_count": len(page_errors), "console_error_count": len(console_errors)},
        )
    return AccessibilityCheck(
        check_id="RA08",
        title="Rendered page has no browser runtime errors",
        status="pass",
        severity="major",
        evidence="No rendered page errors or console errors were observed.",
        evidence_key="render.console",
        confidence=0.75,
        related_wcag=[],
        related_gigw_clauses=["L06"],
        metadata={"page_error_count": 0, "console_error_count": 0},
    )


def analyze_rendered_accessibility(rendered_evidence: dict[str, Any] | None) -> dict[str, Any]:
    if not rendered_evidence:
        return {
            "status": "not_requested",
            "engine": "rendered_accessibility_static",
            "generated_at": _now_iso(),
            "checks": [],
            "summary": {
                "check_count": 0,
                "pass_count": 0,
                "fail_count": 0,
                "warning_count": 0,
                "not_checked_count": 0,
                "confidence": 0,
                "analysis_note": "Rendered accessibility analysis was not requested.",
            },
        }

    if rendered_evidence.get("status") != "completed":
        return {
            "status": "not_checked",
            "engine": "rendered_accessibility_static",
            "generated_at": _now_iso(),
            "checks": [],
            "summary": {
                "check_count": 0,
                "pass_count": 0,
                "fail_count": 0,
                "warning_count": 0,
                "not_checked_count": 1,
                "confidence": 0,
                "analysis_note": (
                    "Rendered accessibility analysis requires completed rendered evidence. "
                    f"Rendered status was '{rendered_evidence.get('status')}'."
                ),
            },
        }

    checks = [
        _check_document_language(rendered_evidence),
        *_check_heading_structure(rendered_evidence),
        _check_landmarks(rendered_evidence),
        _check_forms(rendered_evidence),
        _check_buttons(rendered_evidence),
        _check_images(rendered_evidence),
        _check_runtime_errors(rendered_evidence),
    ]
    check_dicts = [check.to_dict() for check in checks]
    counts = Counter(check["status"] for check in check_dicts)
    fail_count = counts.get("fail", 0)
    warning_count = counts.get("warning", 0)
    not_checked_count = counts.get("not_checked", 0)
    confidence_values = [float(check["confidence"]) for check in check_dicts]
    confidence = round(sum(confidence_values) / len(confidence_values), 3) if confidence_values else 0

    return {
        "status": _status_from_counts(fail_count, warning_count, not_checked_count),
        "engine": "rendered_accessibility_static",
        "generated_at": _now_iso(),
        "checks": check_dicts,
        "summary": {
            "check_count": len(check_dicts),
            "pass_count": counts.get("pass", 0),
            "fail_count": fail_count,
            "warning_count": warning_count,
            "not_checked_count": not_checked_count,
            "confidence": confidence,
            "analysis_note": (
                "This is deterministic rendered accessibility analysis from browser evidence. "
                "It is not a complete WCAG audit and should be combined with axe/Pa11y and manual review."
            ),
        },
    }
