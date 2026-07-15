from __future__ import annotations

import re
from collections import defaultdict
from typing import Any
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


PLACEHOLDER_TITLES = {
    "document",
    "home",
    "homepage",
    "new page",
    "page",
    "untitled",
    "website",
}
MAX_NAV_SIGNATURE_LINKS = 12
SENSORY_CHARACTERISTIC_TERMS = (
    "above",
    "below",
    "blue",
    "bottom",
    "circle",
    "circular",
    "colour",
    "color",
    "green",
    "large",
    "left",
    "loud",
    "orange",
    "red",
    "right",
    "round",
    "shape",
    "small",
    "sound",
    "square",
    "top",
    "triangle",
    "yellow",
)
INSTRUCTION_TERMS = (
    "choose",
    "click",
    "press",
    "select",
    "tap",
    "use",
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def _completed_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        page
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    ]


def _page_url(page: dict[str, Any]) -> str | None:
    return page.get("final_url") or page.get("requested_url")


def _normalize_url(value: str | None, base_url: str | None = None) -> str:
    if not value:
        return ""
    absolute = urljoin(base_url or "", str(value))
    without_fragment, _fragment = urldefrag(absolute)
    parsed = urlsplit(without_fragment)
    if not parsed.scheme or not parsed.netloc:
        return without_fragment.strip()
    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            parsed.query,
            "",
        )
    )


def _link_name(link: dict[str, Any]) -> str:
    return " ".join(
        " ".join(str(link.get(key) or "").split())
        for key in ("aria_label", "title", "text")
        if str(link.get(key) or "").strip()
    ).strip()


def _nav_signature(page: dict[str, Any]) -> list[tuple[str, str]]:
    signals = page.get("signals") or {}
    page_url = _page_url(page)
    links = [
        link
        for link in signals.get("links") or []
        if isinstance(link, dict)
    ]
    signature: list[tuple[str, str]] = []
    for link in links[:MAX_NAV_SIGNATURE_LINKS]:
        href = _normalize_url(link.get("href"), page_url)
        name = _link_name(link).casefold()
        if href or name:
            signature.append((href, name))
    return signature


def _crawl_scope_exhausted(audit_result: dict[str, Any]) -> bool:
    crawl = audit_result.get("crawl") or {}
    rendered_second_pass = ((audit_result.get("rendered_link_discovery") or {}).get("second_pass") or {})
    supplemental_scope_exhausted = (
        not rendered_second_pass
        or (
            rendered_second_pass.get("status") == "completed"
            and int(rendered_second_pass.get("remaining_target_count") or 0) == 0
        )
    )
    return bool(
        crawl.get("status") == "completed"
        and crawl.get("stop_reason") == "queue_exhausted"
        and int(crawl.get("frontier_url_count") or 0) == 0
        and supplemental_scope_exhausted
    )


def _accessibility_checks_for_clause(audit_result: dict[str, Any], clause_id: str) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    analyses: list[dict[str, Any]] = []
    primary = audit_result.get("accessibility_analysis")
    if isinstance(primary, dict):
        analyses.append(primary)
    for analysis in audit_result.get("accessibility_analyses") or []:
        if isinstance(analysis, dict):
            analyses.append(analysis)

    for analysis in analyses:
        for check in analysis.get("checks") or []:
            if not isinstance(check, dict):
                continue
            if clause_id in {str(item) for item in check.get("related_gigw_clauses") or []}:
                checks.append(check)
    return checks


def _finding(
    clause_id: str,
    status: str,
    evidence: str,
    fix: str,
    locations: list[dict[str, Any]],
    *,
    confidence: float,
    manual_review_reason: str | None = None,
    metadata: dict[str, Any] | None = None,
    method: str = "rule",
    automation_level: str = "automated",
) -> Finding:
    clause = get_clause_catalog().require(clause_id)
    return Finding(
        clause_id=clause_id,
        domain=clause.domain.value,
        title=clause.title,
        status=status,
        severity=clause.severity.value,
        evidence=evidence,
        fix=fix,
        automatable=True,
        reference=clause.gigw_reference,
        method=method,
        automation_level=automation_level,
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        evidence_locations=locations,
        metadata={"scope": "all_completed_crawl_pages", **(metadata or {})},
    )


def _scope_locations(
    pages: list[dict[str, Any]],
    *,
    signal: str,
    value: Any,
    evidence_type: str = "crawl_scope_signal",
) -> list[dict[str, Any]]:
    return [
        {
            "page_url": _page_url(page),
            "evidence_type": evidence_type,
            "signal": signal,
            "value": value,
            "source": "sitewide_accessibility_check",
        }
        for page in pages[:100]
    ]


def _visible_instruction_sentences(page: dict[str, Any]) -> list[str]:
    text_sources = [
        str((page.get("signals") or {}).get("visible_text_sample") or ""),
        " ".join(
            str(heading.get("text") or "")
            for heading in (page.get("signals") or {}).get("headings") or []
            if isinstance(heading, dict)
        ),
    ]
    sentences: list[str] = []
    for source in text_sources:
        for sentence in SENTENCE_SPLIT_RE.split(source):
            cleaned = " ".join(sentence.split())
            if cleaned:
                sentences.append(cleaned[:500])
    return sentences


def _sensory_instruction_candidates(page: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for sentence in _visible_instruction_sentences(page):
        lowered = sentence.casefold()
        matched_instruction_terms = [
            term
            for term in INSTRUCTION_TERMS
            if re.search(rf"\b{re.escape(term)}\b", lowered)
        ]
        matched_sensory_terms = [
            term
            for term in SENSORY_CHARACTERISTIC_TERMS
            if re.search(rf"\b{re.escape(term)}\b", lowered)
        ]
        if matched_instruction_terms and matched_sensory_terms:
            candidates.append(
                {
                    "text": sentence,
                    "instruction_terms": matched_instruction_terms,
                    "sensory_terms": matched_sensory_terms,
                }
            )
    return candidates


def _visual_inputs_for_clause(audit_result: dict[str, Any], clause_id: str) -> list[dict[str, Any]]:
    manifest = audit_result.get("vlm_screenshot_manifest") or {}
    inputs: list[dict[str, Any]] = []
    for screenshot in manifest.get("screenshot_inputs") or []:
        if not isinstance(screenshot, dict):
            continue
        target_ids = {
            str(target.get("clause_id"))
            for target in screenshot.get("visual_clause_targets") or []
            if isinstance(target, dict) and target.get("clause_id")
        }
        if clause_id not in target_ids:
            continue
        inputs.append(
            {
                "input_id": screenshot.get("input_id"),
                "page_url": screenshot.get("page_url"),
                "screenshot_path": screenshot.get("screenshot_path"),
                "viewport_name": screenshot.get("viewport_name"),
                "viewport": screenshot.get("viewport"),
                "page_types": screenshot.get("page_types") or [],
                "status": screenshot.get("status"),
            }
        )
    return inputs


def _visual_input_locations(visual_inputs: list[dict[str, Any]], clause_id: str) -> list[dict[str, Any]]:
    return [
        {
            "page_url": visual_input.get("page_url"),
            "evidence_type": "vlm_screenshot_input",
            "signal": f"{clause_id.lower()}_visual_input_ready",
            "value": visual_input.get("screenshot_path"),
            "source": "vlm_screenshot_manifest",
            "metadata": {
                "input_id": visual_input.get("input_id"),
                "viewport_name": visual_input.get("viewport_name"),
                "viewport": visual_input.get("viewport"),
                "page_types": visual_input.get("page_types"),
                "status": visual_input.get("status"),
            },
        }
        for visual_input in visual_inputs
    ]


def _image_text_candidate(image: dict[str, Any]) -> bool:
    text = " ".join(
        str(image.get(key) or "")
        for key in ("src", "alt", "title")
    ).casefold()
    return any(
        marker in text
        for marker in (
            "banner",
            "caption",
            "heading",
            "header",
            "label",
            "notice",
            "poster",
            "text",
            "title",
        )
    )


def check_a01_text_alternatives(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A01",
            "manual",
            "No completed crawl pages were available for text-alternative checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Image/text-alternative evidence was unavailable.",
        )

    pages_with_missing_alt = []
    image_count = 0
    missing_alt_count = 0
    empty_alt_count = 0
    for page in pages:
        signals = page.get("signals") or {}
        page_image_count = int(signals.get("image_count") or 0)
        page_missing_alt = int(signals.get("images_missing_alt") or 0)
        page_empty_alt = int(signals.get("images_empty_alt") or 0)
        image_count += page_image_count
        missing_alt_count += page_missing_alt
        empty_alt_count += page_empty_alt
        if page_missing_alt:
            pages_with_missing_alt.append(page)

    source_pages = pages_with_missing_alt or pages
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_image_inventory",
            "signal": "image_alt_attributes",
            "value": {
                "image_count": int((page.get("signals") or {}).get("image_count") or 0),
                "images_missing_alt": int((page.get("signals") or {}).get("images_missing_alt") or 0),
                "images_empty_alt": int((page.get("signals") or {}).get("images_empty_alt") or 0),
            },
            "source": "sitewide_accessibility_check",
            "metadata": {
                "images": (page.get("signals") or {}).get("all_images") or [],
            },
        }
        for page in source_pages
    ]
    metadata = {
        "checked_page_count": len(pages),
        "image_count": image_count,
        "images_missing_alt": missing_alt_count,
        "images_empty_alt": empty_alt_count,
        "pages_with_missing_alt_count": len(pages_with_missing_alt),
        "alt_meaningfulness_verified": False,
        "decorative_image_intent_verified": False,
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
        "current_evidence_depth": "sitewide_img_alt_attribute_presence",
    }
    if missing_alt_count:
        return _finding(
            "A01",
            "fail",
            f"{missing_alt_count} image(s) across {len(pages_with_missing_alt)} completed page(s) had no alt attribute.",
            "Add text alternatives to informative images and explicit empty alt text for decorative images.",
            locations,
            confidence=0.8,
            metadata=metadata,
        )
    if image_count:
        return _finding(
            "A01",
            "pass",
            f"All {image_count} observed HTML img element(s) had an alt attribute; {empty_alt_count} used empty alt text.",
            "Use VLM/semantic review to verify that each non-text alternative is meaningful and that empty alt text is decorative.",
            locations,
            confidence=0.72,
            manual_review_reason=None,
            metadata=metadata,
        )
    return _finding(
        "A01",
        "partial",
        "No HTML img elements were observed across completed crawl pages.",
        "Verify rendered, CSS, SVG, icon-font and media-based non-text content before treating the clause as not applicable.",
        locations,
        confidence=0.5,
        manual_review_reason=(
            "The static crawl did not expose img elements, but other non-text content can still require text alternatives."
        ),
        metadata=metadata,
    )


def check_a09_sensory_characteristics(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A09",
            "manual",
            "No completed crawl pages were available for sensory-characteristic instruction checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Visible instruction text evidence was unavailable.",
        )

    page_candidates = [
        (page, _sensory_instruction_candidates(page))
        for page in pages
    ]
    affected = [(page, candidates) for page, candidates in page_candidates if candidates]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "visible_text_signal",
            "signal": "sensory_characteristic_instruction_candidates",
            "value": candidates,
            "source": "sitewide_accessibility_check",
        }
        for page, candidates in (affected or page_candidates[:25])
    ]
    metadata = {
        "checked_page_count": len(pages),
        "affected_page_count": len(affected),
        "candidate_instruction_count": sum(len(candidates) for _, candidates in affected),
        "semantic_context_verified": False,
        "current_evidence_depth": "visible_text_sensory_instruction_screening",
    }
    if affected:
        return _finding(
            "A09",
            "fail",
            f"Detected {metadata['candidate_instruction_count']} instruction text candidate(s) on "
            f"{len(affected)} completed page(s) that combine operation verbs with sensory characteristics "
            "such as colour, shape, location, orientation, size or sound.",
            "Rewrite instructions so they identify controls by accessible name or text, not only by colour, shape, position, size or sound.",
            locations,
            confidence=0.78,
            manual_review_reason=None,
            metadata=metadata,
        )
    return _finding(
        "A09",
        "pass",
        f"No visible instruction sentence combining operation verbs with sensory-characteristic terms was detected "
        f"across {len(pages)} completed crawl page(s).",
        "Use NLP/RAG and rendered interaction review to verify all instructions identify controls without relying solely on sensory characteristics.",
        locations,
        confidence=0.62,
        manual_review_reason=None,
        metadata=metadata,
    )


def check_a12_colour_not_only_visual_means(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A12",
            "manual",
            "No completed crawl pages were available for colour-cue evidence.",
            "Run the complete audit again after resolving crawl failures and rendered screenshots are available.",
            [],
            confidence=0.2,
            manual_review_reason="Public text and screenshot evidence was unavailable.",
            method="vlm",
            automation_level="ai_assisted",
        )

    visual_inputs = _visual_inputs_for_clause(audit_result, "A12")
    candidate_pages = [
        (page, _sensory_instruction_candidates(page))
        for page in pages
    ]
    colour_candidate_pages = [
        (
            page,
            [
                candidate
                for candidate in candidates
                if any(term in {"blue", "green", "orange", "red", "yellow", "colour", "color"} for term in candidate["sensory_terms"])
            ],
        )
        for page, candidates in candidate_pages
    ]
    affected = [(page, candidates) for page, candidates in colour_candidate_pages if candidates]
    text_locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "visible_text_signal",
            "signal": "colour_only_instruction_candidates",
            "value": candidates,
            "source": "sitewide_accessibility_check",
        }
        for page, candidates in (affected or colour_candidate_pages[:25])
    ]
    locations = [*text_locations, *_visual_input_locations(visual_inputs, "A12")]
    candidate_count = sum(len(candidates) for _, candidates in affected)
    metadata = {
        "checked_page_count": len(pages),
        "affected_page_count": len(affected),
        "candidate_instruction_count": candidate_count,
        "visual_input_count": len(visual_inputs),
        "ready_for_vlm": bool(visual_inputs),
        "visual_cue_redundancy_verified": False,
        "current_evidence_depth": (
            "visible_text_colour_instruction_screening_and_vlm_screenshot_inputs"
            if visual_inputs
            else "visible_text_colour_instruction_screening"
        ),
    }
    if affected:
        return _finding(
            "A12",
            "fail",
            (
                f"Detected {candidate_count} instruction text candidate(s) on {len(affected)} completed page(s) "
                "that combine operation verbs with colour terms."
            ),
            "Ensure colour-coded information, controls and states also have text, icons, patterns, labels, or other non-colour cues.",
            locations,
            confidence=0.78,
            manual_review_reason=None,
            metadata=metadata,
            method="vlm",
            automation_level="ai_assisted",
        )
    return _finding(
        "A12",
        "pass",
        (
            f"No visible colour-only instruction text candidate was detected across {len(pages)} completed page(s)."
            + (
                f" {len(visual_inputs)} screenshot input(s) are available for VLM review of colour-coded states."
                if visual_inputs
                else ""
            )
        ),
        "Use rendered screenshot/VLM review to verify colour is not the only means for links, alerts, charts, errors, required fields and state changes.",
        locations,
        confidence=0.64 if visual_inputs else 0.56,
        manual_review_reason=None,
        metadata=metadata,
        method="vlm",
        automation_level="ai_assisted",
    )


def check_a16_images_of_text(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A16",
            "manual",
            "No completed crawl pages were available for images-of-text evidence.",
            "Run the complete audit again after resolving crawl failures and rendered screenshots are available.",
            [],
            confidence=0.2,
            manual_review_reason="Public image and screenshot evidence was unavailable.",
            method="vlm",
            automation_level="ai_assisted",
        )

    visual_inputs = _visual_inputs_for_clause(audit_result, "A16")
    page_candidates: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    image_count = 0
    for page in pages:
        images = [
            image
            for image in (page.get("signals") or {}).get("all_images") or []
            if isinstance(image, dict)
        ]
        image_count += len(images)
        candidates = [image for image in images if _image_text_candidate(image)]
        if candidates:
            page_candidates.append((page, candidates))

    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_image_inventory",
            "signal": "images_of_text_candidates",
            "value": candidates[:25],
            "source": "sitewide_accessibility_check",
        }
        for page, candidates in (page_candidates or [(page, []) for page in pages[:25]])
    ]
    locations.extend(_visual_input_locations(visual_inputs, "A16"))
    candidate_count = sum(len(candidates) for _, candidates in page_candidates)
    metadata = {
        "checked_page_count": len(pages),
        "image_count": image_count,
        "candidate_page_count": len(page_candidates),
        "image_text_candidate_count": candidate_count,
        "visual_input_count": len(visual_inputs),
        "ready_for_vlm": bool(visual_inputs),
        "ocr_text_extracted_from_images": False,
        "essential_or_customizable_exception_verified": False,
        "current_evidence_depth": (
            "html_image_text_candidate_inventory_and_vlm_screenshot_inputs"
            if visual_inputs
            else "html_image_text_candidate_inventory"
        ),
    }
    if page_candidates:
        return _finding(
            "A16",
            "fail",
            (
                f"Detected {candidate_count} possible image-of-text candidate(s) on "
                f"{len(page_candidates)} completed page(s)."
            ),
            "Replace non-essential images of text with real styled text, or document an allowed exception and provide equivalent text alternatives.",
            locations,
            confidence=0.76,
            manual_review_reason=None,
            metadata=metadata,
            method="vlm",
            automation_level="ai_assisted",
        )
    return _finding(
        "A16",
        "pass",
        (
            f"Screened {image_count} HTML image(s) across {len(pages)} completed page(s) and found no configured "
            "image-of-text filename/alt/title candidates."
            + (
                f" {len(visual_inputs)} screenshot input(s) are available for VLM/OCR review."
                if visual_inputs
                else ""
            )
        ),
        "Run OCR/VLM review on rendered screenshots and image assets before accepting that text is not conveyed through images.",
        locations,
        confidence=0.64 if visual_inputs else 0.54,
        manual_review_reason=None,
        metadata=metadata,
        method="vlm",
        automation_level="ai_assisted",
    )


def check_a27_skip_navigation(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A27",
            "manual",
            "No completed crawl pages were available for site-wide skip-navigation checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide skip-navigation evidence was unavailable.",
        )

    invalid_pages = [
        page
        for page in pages
        if not (page.get("signals") or {}).get("has_skip_navigation")
        or not (page.get("signals") or {}).get("skip_navigation_target_valid")
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "skip_navigation_target_valid",
            "value": bool((page.get("signals") or {}).get("skip_navigation_target_valid")),
            "source": "sitewide_accessibility_check",
            "metadata": {
                "has_skip_navigation": bool((page.get("signals") or {}).get("has_skip_navigation")),
                "skip_navigation_links": (page.get("signals") or {}).get("skip_navigation_links") or [],
            },
        }
        for page in (invalid_pages or pages)
    ]
    if invalid_pages:
        return _finding(
            "A27",
            "fail",
            f"{len(invalid_pages)} of {len(pages)} completed crawl page(s) lacked a valid skip-navigation link and target.",
            "Provide and verify a working mechanism to bypass repeated content on every applicable page.",
            locations,
            confidence=0.88,
            metadata={
                "checked_page_count": len(pages),
                "invalid_page_count": len(invalid_pages),
                "current_evidence_depth": "skip_link_and_target_screening",
            },
        )
    if not _crawl_scope_exhausted(audit_result):
        return _finding(
            "A27",
            "partial",
            f"All {len(pages)} completed crawl page(s) exposed a skip-navigation link with a valid target, "
            "but the complete public-site scope was not exhausted.",
            "Verify the skip-navigation mechanism across remaining and excluded page templates.",
            locations,
            confidence=0.82,
            manual_review_reason="Clean sampled evidence cannot prove the mechanism exists on every page.",
            metadata={
                "checked_page_count": len(pages),
                "invalid_page_count": 0,
                "crawl_exhausted": False,
            },
        )
    return _finding(
        "A27",
        "pass",
        f"All {len(pages)} completed crawl page(s) exposed a skip-navigation link with a valid in-page target.",
        "Keep the skip-navigation mechanism consistent across every page template.",
        locations,
        confidence=0.94,
        metadata={"checked_page_count": len(pages), "invalid_page_count": 0, "crawl_exhausted": True},
    )


def check_a38_default_language(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A38",
            "manual",
            "No completed crawl pages were available for site-wide language declaration checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide default-language evidence was unavailable.",
        )

    missing_pages = [
        page for page in pages if not str((page.get("signals") or {}).get("language") or "").strip()
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "language",
            "value": (page.get("signals") or {}).get("language"),
            "source": "sitewide_accessibility_check",
        }
        for page in (missing_pages or pages)
    ]
    if missing_pages:
        return _finding(
            "A38",
            "fail",
            f"{len(missing_pages)} of {len(pages)} completed crawl page(s) had no default language declaration.",
            "Declare the correct default human language on the html element of every page template.",
            locations,
            confidence=0.94,
            metadata={"checked_page_count": len(pages), "missing_language_page_count": len(missing_pages)},
        )
    languages = sorted({str((page.get("signals") or {}).get("language")) for page in pages})
    if not _crawl_scope_exhausted(audit_result):
        return _finding(
            "A38",
            "partial",
            f"All {len(pages)} completed crawl page(s) declared a default language, but the complete "
            "public-site scope was not exhausted.",
            "Verify valid default-language declarations across remaining and excluded page templates.",
            locations,
            confidence=0.86,
            manual_review_reason="Clean sampled evidence cannot prove the default language is declared on every page.",
            metadata={
                "checked_page_count": len(pages),
                "missing_language_page_count": 0,
                "observed_languages": languages,
                "crawl_exhausted": False,
            },
        )
    return _finding(
        "A38",
        "pass",
        f"All {len(pages)} completed crawl page(s) declared a default language: {', '.join(languages)}.",
        "Keep valid language declarations consistent across every page template.",
        locations,
        confidence=0.94,
        metadata={"checked_page_count": len(pages), "observed_languages": languages, "crawl_exhausted": True},
    )


def check_a45_form_labels(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A45",
            "manual",
            "No completed crawl pages were available for site-wide form-label checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide form-label evidence was unavailable.",
        )

    affected_pages = [
        page
        for page in pages
        if int((page.get("signals") or {}).get("form_controls_missing_labels") or 0) > 0
    ]
    missing_label_count = sum(
        int((page.get("signals") or {}).get("form_controls_missing_labels") or 0)
        for page in affected_pages
    )
    form_control_count = 0
    form_count = 0
    for page in pages:
        signals = page.get("signals") or {}
        forms = signals.get("forms") or []
        form_count += int(signals.get("form_count") or len(forms) or 0)
        explicit_control_count = signals.get("form_control_count")
        if explicit_control_count is not None:
            form_control_count += int(explicit_control_count or 0)
            continue
        for form in forms:
            if isinstance(form, dict):
                form_control_count += int(
                    form.get("control_count")
                    or form.get("input_count")
                    or form.get("field_count")
                    or 0
                )
    crawl_exhausted = _crawl_scope_exhausted(audit_result)
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "form_controls_missing_labels",
            "value": int((page.get("signals") or {}).get("form_controls_missing_labels") or 0),
            "source": "sitewide_accessibility_check",
            "metadata": {"forms": (page.get("signals") or {}).get("forms") or []},
        }
        for page in (affected_pages or pages)
    ]
    if affected_pages:
        return _finding(
            "A45",
            "fail",
            f"{missing_label_count} form control(s) without accessible labels were found across "
            f"{len(affected_pages)} of {len(pages)} completed crawl page(s).",
            "Associate every user-input control with an explicit, implicit or programmatic accessible label.",
            locations,
            confidence=0.94,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(affected_pages),
                "missing_label_count": missing_label_count,
                "form_control_count": form_control_count,
                "form_count": form_count,
                "crawl_exhausted": crawl_exhausted,
            },
        )
    if crawl_exhausted and form_control_count > 0:
        return _finding(
            "A45",
            "pass",
            f"All {form_control_count} observed public form control(s) had accessible labels across "
            f"{len(pages)} completed crawl page(s).",
            "Keep labels and input instructions consistent across new public forms and dynamic form states.",
            locations,
            confidence=0.9,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": 0,
                "missing_label_count": 0,
                "form_control_count": form_control_count,
                "form_count": form_count,
                "crawl_exhausted": True,
            },
        )
    if crawl_exhausted and form_count == 0 and form_control_count == 0:
        return _finding(
            "A45",
            "not_applicable",
            f"No public form controls were observed across {len(pages)} completed crawl page(s).",
            "Re-run this check when public input forms are added.",
            locations,
            confidence=0.9,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": 0,
                "missing_label_count": 0,
                "form_control_count": 0,
                "form_count": 0,
                "crawl_exhausted": True,
            },
        )
    return _finding(
        "A45",
        "partial",
        f"No unlabeled form controls were detected across {len(pages)} completed crawl page(s). "
        "The clarity and completeness of labels and instructions still require review.",
        "Review labels and instructions for clarity, expected formats and required input guidance.",
        locations,
        confidence=0.82,
        manual_review_reason=(
            "Automated checks verify accessible label presence but cannot prove that every label "
            "and instruction is clear or sufficient."
        ),
        metadata={
            "checked_page_count": len(pages),
            "affected_page_count": 0,
            "missing_label_count": 0,
            "form_control_count": form_control_count,
            "form_count": form_count,
            "crawl_exhausted": crawl_exhausted,
        },
    )


def check_a28_page_titles(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A28",
            "manual",
            "No completed crawl pages were available for site-wide page-title checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide page-title evidence was unavailable.",
        )

    missing_pages: list[dict[str, Any]] = []
    placeholder_pages: list[dict[str, Any]] = []
    titles_to_pages: dict[str, list[dict[str, Any]]] = {}
    for page in pages:
        title = str((page.get("signals") or {}).get("title") or "").strip()
        if not title:
            missing_pages.append(page)
            continue
        if title.casefold() in PLACEHOLDER_TITLES:
            placeholder_pages.append(page)
        titles_to_pages.setdefault(title.casefold(), []).append(page)

    duplicate_groups = {
        title: grouped_pages
        for title, grouped_pages in titles_to_pages.items()
        if len(grouped_pages) > 1
    }
    affected_pages = list(
        {
            id(page): page
            for page in [
                *missing_pages,
                *placeholder_pages,
                *(page for group in duplicate_groups.values() for page in group),
            ]
        }.values()
    )
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "title",
            "value": (page.get("signals") or {}).get("title"),
            "source": "sitewide_accessibility_check",
        }
        for page in (affected_pages or pages)
    ]
    metadata = {
        "checked_page_count": len(pages),
        "missing_title_page_count": len(missing_pages),
        "placeholder_title_page_count": len(placeholder_pages),
        "duplicate_title_group_count": len(duplicate_groups),
        "duplicate_titles": sorted(duplicate_groups),
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
    }
    if missing_pages or placeholder_pages:
        return _finding(
            "A28",
            "fail",
            f"{len(missing_pages)} page(s) had no title and {len(placeholder_pages)} page(s) used a known "
            f"placeholder title across {len(pages)} completed crawl page(s).",
            "Give every page a non-empty title that describes its topic or purpose.",
            locations,
            confidence=0.96,
            metadata=metadata,
        )
    if duplicate_groups:
        return _finding(
            "A28",
            "partial",
            f"All {len(pages)} completed crawl page(s) had titles, but {len(duplicate_groups)} repeated "
            "title group(s) require review for page-specific descriptiveness.",
            "Use page-specific descriptive titles and review repeated template titles.",
            locations,
            confidence=0.86,
            manual_review_reason=(
                "Repeated titles may be valid for duplicate routes, so their descriptive adequacy requires review."
            ),
            metadata=metadata,
        )
    if metadata["crawl_exhausted"]:
        return _finding(
            "A28",
            "pass",
            f"All {len(pages)} completed crawl page(s) had unique, non-placeholder page titles.",
            "Keep page titles unique and descriptive as new templates and pages are added.",
            locations,
            confidence=0.91,
            metadata=metadata,
        )
    return _finding(
        "A28",
        "partial",
        f"All {len(pages)} completed crawl page(s) had non-placeholder titles. Their semantic "
        "descriptiveness still requires review.",
        "Review each title against the page topic or purpose.",
        locations,
        confidence=0.84,
        manual_review_reason="Title presence is verified, but descriptive quality requires semantic judgement.",
        metadata=metadata,
    )


def check_a13_autoplay_audio_control(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A13",
            "manual",
            "No completed crawl pages were available for autoplay-audio checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Autoplay-audio evidence was unavailable.",
        )

    autoplay_audio_pages = []
    uncontrolled_audio_pages = []
    for page in pages:
        audio_elements = [
            media
            for media in (page.get("signals") or {}).get("media_elements") or []
            if isinstance(media, dict) and media.get("tag") == "audio" and media.get("autoplay")
        ]
        if audio_elements:
            autoplay_audio_pages.append((page, audio_elements))
        uncontrolled = [
            media
            for media in audio_elements
            if not media.get("controls") and not media.get("muted")
        ]
        if uncontrolled:
            uncontrolled_audio_pages.append((page, uncontrolled))

    source_records = uncontrolled_audio_pages or autoplay_audio_pages
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "autoplay_audio",
            "value": media_elements,
            "source": "sitewide_accessibility_check",
        }
        for page, media_elements in source_records
    ]
    if uncontrolled_audio_pages:
        return _finding(
            "A13",
            "fail",
            f"Autoplay audio without native controls or muted state was found on {len(uncontrolled_audio_pages)} completed page(s).",
            "Do not autoplay audio for more than three seconds unless users can pause, stop, or independently control its volume.",
            locations,
            confidence=0.94,
            metadata={
                "checked_page_count": len(pages),
                "autoplay_audio_page_count": len(autoplay_audio_pages),
                "uncontrolled_autoplay_audio_page_count": len(uncontrolled_audio_pages),
            },
        )
    if autoplay_audio_pages:
        return _finding(
            "A13",
            "partial",
            f"Autoplay audio was found on {len(autoplay_audio_pages)} completed page(s), but controls or muted state were present in static markup.",
            "Verify rendered behavior: audio duration, independent volume control, and whether autoplay starts without user action.",
            locations,
            confidence=0.72,
            manual_review_reason="Static markup cannot prove playback duration or custom script controls.",
            metadata={
                "checked_page_count": len(pages),
                "autoplay_audio_page_count": len(autoplay_audio_pages),
                "uncontrolled_autoplay_audio_page_count": 0,
            },
        )
    exhausted = _crawl_scope_exhausted(audit_result)
    if exhausted:
        return _finding(
            "A13",
            "pass",
            f"No autoplay audio element was detected across {len(pages)} completed page(s) in the exhausted public crawl scope.",
            "Keep audio from starting automatically unless users can pause, stop, or independently control its volume.",
            _scope_locations(
                pages,
                signal="autoplay_audio",
                value={"autoplay_audio_page_count": 0},
                evidence_type="media_scope",
            ),
            confidence=0.82,
            manual_review_reason=None,
            metadata={
                "checked_page_count": len(pages),
                "autoplay_audio_page_count": 0,
                "crawl_exhausted": True,
            },
        )
    return _finding(
        "A13",
        "partial",
        f"No autoplay audio element was detected across {len(pages)} completed crawl page(s).",
        "Verify rendered and scripted audio states on remaining templates and interactive flows.",
        _scope_locations(
            pages,
            signal="autoplay_audio",
            value={"autoplay_audio_page_count": 0},
            evidence_type="media_scope",
        ),
        confidence=0.72,
        manual_review_reason="Absence in static crawl evidence does not prove no scripted autoplay audio exists.",
        metadata={
            "checked_page_count": len(pages),
            "autoplay_audio_page_count": 0,
            "crawl_exhausted": False,
        },
    )


def check_a32_heading_label_purpose(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A32",
            "manual",
            "No completed crawl pages were available for heading and label checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Heading and label evidence was unavailable.",
        )

    direct_failure_pages: list[dict[str, Any]] = []
    affected_pages: list[dict[str, Any]] = []
    for page in pages:
        signals = page.get("signals") or {}
        heading_structure = signals.get("heading_structure") or {}
        has_empty_heading = any(
            not str(heading.get("text") or "").strip()
            for heading in signals.get("headings") or []
            if isinstance(heading, dict)
        )
        missing_label_count = int(signals.get("form_controls_missing_labels") or 0)
        if has_empty_heading or missing_label_count > 0:
            direct_failure_pages.append(page)
        if (
            int(heading_structure.get("h1_count") or 0) == 0
            or int(heading_structure.get("level_skip_count") or 0) > 0
            or has_empty_heading
            or missing_label_count > 0
        ):
            affected_pages.append(page)

    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "heading_label_structure",
            "value": {
                "heading_structure": (page.get("signals") or {}).get("heading_structure") or {},
                "headings": (page.get("signals") or {}).get("headings") or [],
                "form_controls_missing_labels": (page.get("signals") or {}).get("form_controls_missing_labels") or 0,
            },
            "source": "sitewide_accessibility_check",
        }
        for page in (affected_pages or pages)
    ]
    if direct_failure_pages:
        direct_locations = [
            location
            for location in locations
            if location.get("page_url") in {_page_url(page) for page in direct_failure_pages}
        ]
        return _finding(
            "A32",
            "fail",
            f"Empty heading or missing label evidence was found on {len(direct_failure_pages)} of {len(pages)} completed page(s).",
            "Provide descriptive heading text and programmatically associated labels for controls; then rerun the audit.",
            direct_locations,
            confidence=0.86,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(direct_failure_pages),
                "current_evidence_depth": "direct_empty_heading_missing_label_detection",
            },
        )
    rendered_checks = _accessibility_checks_for_clause(audit_result, "A32")
    rendered_failures = [
        check for check in rendered_checks if str(check.get("status") or "").casefold() == "fail"
    ]
    rendered_warnings = [
        check for check in rendered_checks if str(check.get("status") or "").casefold() == "warning"
    ]
    rendered_locations = [
        {
            "page_url": check.get("page_url"),
            "evidence_type": "rendered_accessibility_check",
            "signal": check.get("check_id") or "accessibility_check",
            "value": check.get("evidence"),
            "source": "rendered_accessibility_analysis",
            "metadata": check.get("metadata") or {},
        }
        for check in rendered_failures or rendered_warnings or rendered_checks
    ]
    if rendered_failures:
        return _finding(
            "A32",
            "fail",
            f"Rendered accessibility evidence found {len(rendered_failures)} heading/label failure check(s).",
            "Ensure rendered headings and labels describe the topic, purpose or expected input clearly.",
            rendered_locations,
            confidence=0.86,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(rendered_failures),
                "rendered_a32_check_count": len(rendered_checks),
                "current_evidence_depth": "rendered_heading_label_screening",
            },
        )
    if affected_pages:
        return _finding(
            "A32",
            "partial",
            f"Heading or label structure review candidates were found on {len(affected_pages)} of {len(pages)} completed page(s).",
            "Review the cited pages for descriptive headings, labels, skipped heading levels, empty headings, and missing form labels.",
            locations,
            confidence=0.76,
            manual_review_reason="Structure problems are strong candidates, but descriptive topic/purpose quality requires semantic judgement.",
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(affected_pages),
                "current_evidence_depth": "heading_label_structure_screening",
            },
        )
    if rendered_warnings:
        return _finding(
            "A32",
            "partial",
            f"Rendered accessibility evidence found {len(rendered_warnings)} heading/label warning check(s).",
            "Review rendered heading hierarchy and label text for semantic descriptiveness against page purpose.",
            rendered_locations,
            confidence=0.74,
            manual_review_reason="Rendered warning evidence identifies structure candidates but does not by itself prove semantic failure.",
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(rendered_warnings),
                "rendered_a32_check_count": len(rendered_checks),
                "current_evidence_depth": "rendered_heading_label_warning_screening",
            },
        )
    if rendered_checks and _crawl_scope_exhausted(audit_result):
        return _finding(
            "A32",
            "pass",
            f"No static heading/label structural gap was detected across {len(pages)} completed page(s), and rendered A32 checks passed.",
            "Continue validating semantic heading and label text when new templates or forms are added.",
            rendered_locations or locations,
            confidence=0.82,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": 0,
                "rendered_a32_check_count": len(rendered_checks),
                "crawl_exhausted": True,
                "current_evidence_depth": "static_and_rendered_heading_label_screening",
            },
        )
    return _finding(
        "A32",
        "partial",
        f"No empty heading, missing H1, skipped heading level, or missing form-label signal was found across {len(pages)} completed page(s).",
        "Use NLP judgement with separate retrieval-grounded clause context to judge whether headings and labels actually describe topic or purpose.",
        locations,
        confidence=0.68,
        manual_review_reason="Clean structural evidence does not prove semantic descriptiveness.",
        metadata={
            "checked_page_count": len(pages),
            "affected_page_count": 0,
            "rendered_a32_check_count": len(rendered_checks),
        },
    )


def check_a30_link_purpose(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A30",
            "manual",
            "No completed crawl pages were available for site-wide link-purpose screening.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide link-purpose evidence was unavailable.",
        )

    affected_pages = [
        page
        for page in pages
        if int((page.get("signals") or {}).get("generic_link_count") or 0) > 0
    ]
    unnamed_link_pages = [
        page
        for page in pages
        if int((page.get("signals") or {}).get("unnamed_link_count") or 0) > 0
    ]
    generic_link_count = sum(
        int((page.get("signals") or {}).get("generic_link_count") or 0)
        for page in affected_pages
    )
    unnamed_link_count = sum(
        int((page.get("signals") or {}).get("unnamed_link_count") or 0)
        for page in unnamed_link_pages
    )
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "generic_links",
            "value": {
                "generic_link_count": int((page.get("signals") or {}).get("generic_link_count") or 0),
                "unnamed_link_count": int((page.get("signals") or {}).get("unnamed_link_count") or 0),
            },
            "source": "sitewide_accessibility_check",
            "metadata": {
                "generic_links": (page.get("signals") or {}).get("generic_links") or [],
                "unnamed_links": (page.get("signals") or {}).get("unnamed_links") or [],
            },
        }
        for page in (unnamed_link_pages or affected_pages or pages)
    ]
    if unnamed_link_pages:
        return _finding(
            "A30",
            "fail",
            f"{unnamed_link_count} link(s) had no programmatically determinable accessible name across {len(unnamed_link_pages)} of {len(pages)} completed page(s).",
            "Give every link meaningful text or an accessible name, including image links through alt text or aria-label.",
            locations,
            confidence=0.88,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(unnamed_link_pages),
                "generic_link_count": generic_link_count,
                "unnamed_link_count": unnamed_link_count,
                "current_evidence_depth": "direct_unnamed_link_detection",
            },
        )
    if affected_pages:
        evidence = (
            f"{generic_link_count} generic link-text candidate(s) were found across "
            f"{len(affected_pages)} of {len(pages)} completed crawl page(s)."
        )
        fix = "Replace ambiguous link text or provide programmatically associated context that identifies its purpose."
    else:
        evidence = (
            f"No known generic link-text candidates were found across {len(pages)} completed crawl page(s)."
        )
        fix = "Review link text together with its programmatically determined context and destination."
    return _finding(
        "A30",
        "fail" if affected_pages else "pass",
        evidence if affected_pages else f"{evidence} No generic or unnamed link-purpose issue was observed in the crawl scope.",
        fix,
        locations,
        confidence=0.78 if affected_pages else 0.72,
        manual_review_reason=None,
        metadata={
            "checked_page_count": len(pages),
            "affected_page_count": len(affected_pages),
            "generic_link_count": generic_link_count,
            "unnamed_link_count": unnamed_link_count,
            "current_evidence_depth": "generic_link_candidate_screening",
        },
    )


def check_a48_markup_unique_ids(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A48",
            "manual",
            "No completed crawl pages were available for markup uniqueness checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Markup evidence was unavailable.",
        )

    duplicate_pages = [
        page for page in pages if int((page.get("signals") or {}).get("duplicate_id_count") or 0) > 0
    ]
    duplicate_count = sum(int((page.get("signals") or {}).get("duplicate_id_count") or 0) for page in duplicate_pages)
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "duplicate_ids",
            "value": (page.get("signals") or {}).get("duplicate_ids") or [],
            "source": "sitewide_accessibility_check",
        }
        for page in (duplicate_pages or pages)
    ]
    if duplicate_pages:
        return _finding(
            "A48",
            "fail",
            f"Duplicate HTML id values were found on {len(duplicate_pages)} completed page(s), with {duplicate_count} duplicated id name(s).",
            "Ensure every id value is unique within each HTML document and validate generated markup.",
            locations,
            confidence=0.94,
            metadata={
                "checked_page_count": len(pages),
                "duplicate_id_page_count": len(duplicate_pages),
                "duplicate_id_count": duplicate_count,
            },
        )
    if _crawl_scope_exhausted(audit_result):
        return _finding(
            "A48",
            "pass",
            f"No duplicate HTML id values were detected across {len(pages)} completed page(s).",
            "Keep validating generated HTML so every id remains unique within each document.",
            locations,
            confidence=0.94,
            metadata={
                "checked_page_count": len(pages),
                "duplicate_id_page_count": 0,
                "crawl_exhausted": True,
            },
        )
    return _finding(
        "A48",
        "partial",
        f"No duplicate HTML id values were detected across {len(pages)} completed page(s).",
        "Run full HTML validation for tag nesting, duplicate attributes, and dynamic DOM states.",
        locations,
        confidence=0.82,
        manual_review_reason="Unique ids are verified in static HTML, but full markup validity requires validator/tool evidence.",
        metadata={"checked_page_count": len(pages), "duplicate_id_page_count": 0},
    )


def check_a49_name_role_value(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A49",
            "manual",
            "No completed crawl pages were available for name/role/value checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="UI component evidence was unavailable.",
        )

    affected_pages = [
        page
        for page in pages
        if int((page.get("signals") or {}).get("form_controls_missing_labels") or 0) > 0
        or int((page.get("signals") or {}).get("iframes_missing_accessible_name_count") or 0) > 0
        or int((page.get("signals") or {}).get("svg_missing_accessible_text_count") or 0) > 0
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "name_role_value_candidates",
            "value": {
                "form_controls_missing_labels": (page.get("signals") or {}).get("form_controls_missing_labels") or 0,
                "iframes_missing_accessible_name_count": (page.get("signals") or {}).get("iframes_missing_accessible_name_count") or 0,
                "svg_missing_accessible_text_count": (page.get("signals") or {}).get("svg_missing_accessible_text_count") or 0,
            },
            "source": "sitewide_accessibility_check",
            "metadata": {
                "forms": (page.get("signals") or {}).get("forms") or [],
                "iframes": (page.get("signals") or {}).get("iframes") or [],
                "svg_images": (page.get("signals") or {}).get("svg_images") or [],
            },
        }
        for page in (affected_pages or pages)
    ]
    if affected_pages:
        return _finding(
            "A49",
            "fail",
            f"Programmatic name evidence gaps were found on {len(affected_pages)} of {len(pages)} completed page(s).",
            "Provide accessible names for form controls, iframes and meaningful SVG/interface graphics; verify states and values through the accessibility tree.",
            locations,
            confidence=0.9,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(affected_pages),
                "current_evidence_depth": "static_programmatic_name_screening",
            },
        )
    rendered_checks = _accessibility_checks_for_clause(audit_result, "A49")
    rendered_failures = [
        check for check in rendered_checks if str(check.get("status") or "").casefold() == "fail"
    ]
    if rendered_failures:
        return _finding(
            "A49",
            "fail",
            f"Rendered accessibility evidence found {len(rendered_failures)} name/role/value failure check(s).",
            "Provide accessible names and programmatic state/value exposure for rendered controls, then rerun rendered accessibility checks.",
            [
                {
                    "page_url": check.get("page_url"),
                    "evidence_type": "rendered_accessibility_check",
                    "signal": check.get("check_id") or "accessibility_check",
                    "value": check.get("evidence"),
                    "source": "rendered_accessibility_analysis",
                    "metadata": check.get("metadata") or {},
                }
                for check in rendered_failures
            ],
            confidence=0.9,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": len(rendered_failures),
                "rendered_a49_check_count": len(rendered_checks),
                "current_evidence_depth": "rendered_programmatic_name_screening",
            },
        )
    if rendered_checks and _crawl_scope_exhausted(audit_result):
        return _finding(
            "A49",
            "pass",
            f"No static or rendered programmatic-name gap was detected across {len(pages)} completed page(s), and rendered A49 checks passed.",
            "Keep verifying custom widgets, dynamic state changes and generated controls with accessibility-tree evidence.",
            locations,
            confidence=0.86,
            metadata={
                "checked_page_count": len(pages),
                "affected_page_count": 0,
                "rendered_a49_check_count": len(rendered_checks),
                "crawl_exhausted": True,
                "current_evidence_depth": "static_and_rendered_programmatic_name_screening",
            },
        )
    return _finding(
        "A49",
        "partial",
        f"No static form-control, iframe, or SVG accessible-name gap was detected across {len(pages)} completed page(s).",
        "Use rendered accessibility-tree evidence to verify role, state, property, and dynamic value exposure.",
        locations,
        confidence=0.72,
        manual_review_reason="Static accessible-name screening cannot prove all roles, states, and values are programmatically exposed.",
        metadata={
            "checked_page_count": len(pages),
            "affected_page_count": 0,
            "rendered_a49_check_count": len(rendered_checks),
        },
    )


def check_a31_multiple_ways(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A31",
            "manual",
            "No completed crawl pages were available for multiple-ways navigation checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide multiple-ways navigation evidence was unavailable.",
        )

    pages_without_search = [
        page
        for page in pages
        if not bool((page.get("signals") or {}).get("has_search"))
    ]
    sitemap_pages = [
        page
        for page in pages
        if bool((page.get("signals") or {}).get("has_sitemap_link"))
        or "sitemap" in str(_page_url(page) or "").casefold()
    ]
    pages_with_nav = [
        page
        for page in pages
        if bool((page.get("signals") or {}).get("has_nav"))
        or int((page.get("signals") or {}).get("link_count") or 0) >= 3
    ]
    secondary_way_count = int(bool(sitemap_pages)) + int(bool(pages_with_nav))
    source_pages = pages_without_search or pages
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "multiple_ways_navigation",
            "value": {
                "has_search": bool((page.get("signals") or {}).get("has_search")),
                "has_sitemap_link": bool((page.get("signals") or {}).get("has_sitemap_link")),
                "has_nav": bool((page.get("signals") or {}).get("has_nav")),
                "link_count": int((page.get("signals") or {}).get("link_count") or 0),
            },
            "source": "sitewide_accessibility_check",
        }
        for page in source_pages
    ]
    metadata = {
        "checked_page_count": len(pages),
        "pages_without_search_count": len(pages_without_search),
        "sitemap_signal_page_count": len(sitemap_pages),
        "navigation_signal_page_count": len(pages_with_nav),
        "secondary_way_count": secondary_way_count,
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
        "current_evidence_depth": "search_sitemap_navigation_signal_screening",
    }
    if pages_without_search:
        return _finding(
            "A31",
            "partial",
            f"{len(pages_without_search)} of {len(pages)} completed crawl page(s) did not expose a "
            "public search box or search-link signal.",
            "Provide search access from every regular page and at least one additional locating mechanism such as sitemap, table of contents, or complete homepage navigation.",
            locations,
            confidence=0.82,
            manual_review_reason=(
                "Missing search signals are concrete review targets, but process-step pages and alternate "
                "locating mechanisms require scope review."
            ),
            metadata=metadata,
        )
    if secondary_way_count == 0:
        if _crawl_scope_exhausted(audit_result):
            return _finding(
                "A31",
                "fail",
                f"All {len(pages)} completed crawl page(s) exposed search evidence, but no sitemap or broad "
                "navigation signal was observed after the crawl scope was exhausted.",
                "Add or expose a second page-locating mechanism such as sitemap, table of contents, or complete homepage navigation.",
                locations,
                confidence=0.88,
                metadata=metadata,
            )
        return _finding(
            "A31",
            "partial",
            f"All {len(pages)} completed crawl page(s) exposed search evidence, but no sitemap or broad "
            "navigation signal was observed in the bounded crawl.",
            "Add or expose a second page-locating mechanism such as sitemap, table of contents, or complete homepage navigation.",
            locations,
            confidence=0.74,
            manual_review_reason=(
                "Search alone is not enough evidence for multiple ways; public crawl may still miss dynamic or hidden mechanisms."
            ),
            metadata=metadata,
        )
    if _crawl_scope_exhausted(audit_result):
        return _finding(
            "A31",
            "pass",
            f"All {len(pages)} completed crawl page(s) exposed search evidence, and the exhausted crawl observed "
            f"{secondary_way_count} additional locating mechanism signal(s).",
            "Keep search, sitemap and navigation mechanisms available across every regular public page template.",
            locations,
            confidence=0.92,
            metadata=metadata,
        )
    return _finding(
        "A31",
        "partial",
        f"All {len(pages)} completed crawl page(s) exposed search evidence, and the crawl observed "
        f"{secondary_way_count} additional locating mechanism signal(s).",
        "Verify search functionality and confirm that sitemap/navigation paths cover representative public pages.",
        locations,
        confidence=0.84,
        manual_review_reason=(
            "Static crawl evidence can verify search/sitemap/navigation signals, but not search result quality "
            "or complete page-set coverage."
        ),
        metadata=metadata,
    )


def check_a42_repeated_navigation_order(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A42",
            "manual",
            "No completed crawl pages were available for repeated-navigation consistency checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide repeated-navigation evidence was unavailable.",
        )

    pages_with_signatures = [
        (page, _nav_signature(page))
        for page in pages
        if _nav_signature(page)
    ]
    if len(pages_with_signatures) < 2:
        locations = [
            {
                "page_url": _page_url(page),
                "evidence_type": "html_signal",
                "signal": "links",
                "value": len((page.get("signals") or {}).get("links") or []),
                "source": "sitewide_accessibility_check",
            }
            for page in pages
        ]
        return _finding(
            "A42",
            "partial",
            "Fewer than two completed pages exposed enough link-order evidence for repeated-navigation comparison.",
            "Collect and compare representative pages with repeated navigation blocks.",
            locations,
            confidence=0.45,
            manual_review_reason="Repeated-navigation consistency requires at least two comparable pages.",
            metadata={
                "checked_page_count": len(pages),
                "comparable_page_count": len(pages_with_signatures),
                "current_evidence_depth": "top_link_order_screening",
            },
        )

    baseline_page, baseline_signature = pages_with_signatures[0]
    inconsistent_pages: list[dict[str, Any]] = []
    for page, signature in pages_with_signatures[1:]:
        common_links = [
            href
            for href, _name in baseline_signature
            if href and href in {candidate_href for candidate_href, _candidate_name in signature}
        ]
        if len(common_links) < 3:
            continue
        baseline_order = [href for href, _name in baseline_signature if href in common_links]
        current_order = [href for href, _name in signature if href in common_links]
        if baseline_order != current_order:
            inconsistent_pages.append(page)

    source_pages = inconsistent_pages or [page for page, _signature in pages_with_signatures]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "top_link_order",
            "value": [
                {"href": href, "name": name}
                for href, name in _nav_signature(page)
            ],
            "source": "sitewide_accessibility_check",
        }
        for page in source_pages
    ]
    if inconsistent_pages:
        return _finding(
            "A42",
            "fail",
            f"Repeated top-link order differed on {len(inconsistent_pages)} of "
            f"{len(pages_with_signatures)} comparable completed page(s).",
            "Keep repeated navigation mechanisms in the same relative order wherever they recur across pages.",
            locations,
            confidence=0.84,
            metadata={
                "checked_page_count": len(pages),
                "comparable_page_count": len(pages_with_signatures),
                "inconsistent_page_count": len(inconsistent_pages),
                "baseline_page_url": _page_url(baseline_page),
                "current_evidence_depth": "top_link_order_screening",
            },
        )
    exhausted = _crawl_scope_exhausted(audit_result)
    if exhausted:
        return _finding(
            "A42",
            "pass",
            f"No repeated top-link order differences were detected across {len(pages_with_signatures)} "
            "comparable completed page(s) in the exhausted public crawl scope.",
            "Keep repeated navigation mechanisms in the same relative order wherever they recur across pages.",
            locations,
            confidence=0.78,
            manual_review_reason=None,
            metadata={
                "checked_page_count": len(pages),
                "comparable_page_count": len(pages_with_signatures),
                "inconsistent_page_count": 0,
                "crawl_exhausted": True,
                "current_evidence_depth": "top_link_order_screening",
            },
        )
    return _finding(
        "A42",
        "partial",
        f"No repeated top-link order differences were detected across {len(pages_with_signatures)} "
        "comparable completed page(s).",
        "Verify repeated navigation order inside actual header, footer and menu components across all templates.",
        locations,
        confidence=0.7,
        manual_review_reason=(
            "Clean top-link order evidence does not prove every repeated navigation mechanism is consistent."
        ),
        metadata={
            "checked_page_count": len(pages),
            "comparable_page_count": len(pages_with_signatures),
            "inconsistent_page_count": 0,
            "crawl_exhausted": False,
            "current_evidence_depth": "top_link_order_screening",
        },
    )


def check_a43_consistent_component_identification(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A43",
            "manual",
            "No completed crawl pages were available for consistent component-identification checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide component-identification evidence was unavailable.",
        )

    labels_by_href: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    link_records_by_href: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for page in pages:
        page_url = _page_url(page)
        for link in (page.get("signals") or {}).get("links") or []:
            if not isinstance(link, dict):
                continue
            href = _normalize_url(link.get("href"), page_url)
            label = _link_name(link)
            if not href or not label:
                continue
            labels_by_href[href][label.casefold()].add(page_url or "")
            link_records_by_href[href].append(
                {
                    "page_url": page_url,
                    "href": href,
                    "label": label,
                    "text": link.get("text"),
                    "title": link.get("title"),
                    "aria_label": link.get("aria_label"),
                }
            )

    inconsistent_hrefs = {
        href: labels
        for href, labels in labels_by_href.items()
        if len(labels) > 1 and sum(len(page_urls) for page_urls in labels.values()) > 1
    }
    affected_records = [
        record
        for href in sorted(inconsistent_hrefs)
        for record in link_records_by_href[href]
    ]
    locations = [
        {
            "page_url": record.get("page_url"),
            "evidence_type": "html_signal",
            "signal": "same_destination_link_label",
            "value": record.get("label"),
            "source": "sitewide_accessibility_check",
            "metadata": {
                "href": record.get("href"),
                "text": record.get("text"),
                "title": record.get("title"),
                "aria_label": record.get("aria_label"),
            },
        }
        for record in (affected_records or [record for records in link_records_by_href.values() for record in records][:25])
    ]
    if inconsistent_hrefs:
        return _finding(
            "A43",
            "fail",
            f"{len(inconsistent_hrefs)} same-destination link target(s) used multiple accessible names "
            f"across {len(pages)} completed crawl page(s).",
            "Use consistent accessible names for links and controls that perform the same function.",
            locations,
            confidence=0.76,
            manual_review_reason=None,
            metadata={
                "checked_page_count": len(pages),
                "same_destination_group_count": len(labels_by_href),
                "inconsistent_destination_count": len(inconsistent_hrefs),
                "current_evidence_depth": "same_destination_accessible_name_screening",
            },
        )
    return _finding(
        "A43",
        "pass",
        f"No same-destination link accessible-name inconsistency was detected across "
        f"{len(labels_by_href)} destination group(s) on {len(pages)} completed page(s).",
        "Review repeated controls, icons, scripts and form actions for consistent names beyond link destination matching.",
        locations,
        confidence=0.68,
        manual_review_reason=None,
        metadata={
            "checked_page_count": len(pages),
            "same_destination_group_count": len(labels_by_href),
            "inconsistent_destination_count": 0,
            "current_evidence_depth": "same_destination_accessible_name_screening",
        },
    )


def _form_error_stats(page: dict[str, Any]) -> dict[str, int]:
    forms = [
        form
        for form in (page.get("signals") or {}).get("forms") or []
        if isinstance(form, dict)
    ]
    return {
        "form_count": len(forms),
        "invalid_control_count": sum(int(form.get("invalid_control_count") or 0) for form in forms),
        "required_control_count": sum(int(form.get("required_control_count") or 0) for form in forms),
        "described_control_count": sum(int(form.get("described_control_count") or 0) for form in forms),
    }


def _form_error_locations(pages: list[dict[str, Any]], signal: str) -> list[dict[str, Any]]:
    return [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": signal,
            "value": _form_error_stats(page),
            "source": "sitewide_accessibility_check",
            "metadata": {"forms": (page.get("signals") or {}).get("forms") or []},
        }
        for page in pages
    ]


def check_a44_input_errors_identified(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A44",
            "manual",
            "No completed crawl pages were available for input-error identification checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide form-error evidence was unavailable.",
        )

    pages_with_forms = [page for page in pages if _form_error_stats(page)["form_count"] > 0]
    if not pages_with_forms:
        return _finding(
            "A44",
            "not_applicable",
            "No public forms were observed across completed crawl pages, so input-error identification is not applicable to this public run.",
            "Re-run this check when public input forms are added or exposed.",
            _form_error_locations(pages, "forms"),
            confidence=0.82,
            manual_review_reason=None,
            metadata={
                "checked_page_count": len(pages),
                "form_page_count": 0,
                "current_evidence_depth": "static_form_error_state_screening",
            },
        )

    invalid_pages = [page for page in pages_with_forms if _form_error_stats(page)["invalid_control_count"] > 0]
    undescribed_invalid_pages = [
        page
        for page in invalid_pages
        if _form_error_stats(page)["described_control_count"] < _form_error_stats(page)["invalid_control_count"]
    ]
    invalid_control_count = sum(_form_error_stats(page)["invalid_control_count"] for page in invalid_pages)
    described_control_count = sum(_form_error_stats(page)["described_control_count"] for page in invalid_pages)
    if undescribed_invalid_pages:
        return _finding(
            "A44",
            "fail",
            f"{len(undescribed_invalid_pages)} completed page(s) exposed invalid-control state with fewer "
            f"described controls than invalid controls. Static evidence counted {invalid_control_count} "
            f"invalid control(s) and {described_control_count} described control(s).",
            "Associate every detected input error with clear text that identifies the affected field and describes the error.",
            _form_error_locations(undescribed_invalid_pages, "invalid_form_controls"),
            confidence=0.82,
            metadata={
                "checked_page_count": len(pages),
                "form_page_count": len(pages_with_forms),
                "invalid_control_count": invalid_control_count,
                "described_control_count": described_control_count,
                "affected_page_count": len(undescribed_invalid_pages),
                "dynamic_form_probe_pending": True,
                "current_evidence_depth": "static_form_error_state_screening",
            },
        )
    return _finding(
        "A44",
        "partial",
        f"{len(pages_with_forms)} completed page(s) exposed public forms. Static evidence found "
        f"{invalid_control_count} invalid-control signal(s); dynamic error-message workflows were not exercised.",
        "Run safe rendered form probes and verify that detected errors are identified in text.",
        _form_error_locations(invalid_pages or pages_with_forms, "form_error_identification"),
        confidence=0.66 if invalid_pages else 0.58,
        manual_review_reason=(
            "Static form markup cannot prove automatic error detection, text error identification, or all validation states."
        ),
        metadata={
            "checked_page_count": len(pages),
            "form_page_count": len(pages_with_forms),
            "invalid_control_count": invalid_control_count,
            "described_control_count": described_control_count,
            "affected_page_count": 0,
            "dynamic_form_probe_pending": True,
            "current_evidence_depth": "static_form_error_state_screening",
        },
    )


def check_a46_error_suggestions(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "A46",
            "manual",
            "No completed crawl pages were available for input-error suggestion checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide form-suggestion evidence was unavailable.",
        )

    pages_with_forms = [page for page in pages if _form_error_stats(page)["form_count"] > 0]
    if not pages_with_forms:
        return _finding(
            "A46",
            "not_applicable",
            "No public forms were observed across completed crawl pages, so correction suggestions are not applicable to this public run.",
            "Re-run this check when public input forms are added or exposed.",
            _form_error_locations(pages, "forms"),
            confidence=0.82,
            manual_review_reason=None,
            metadata={
                "checked_page_count": len(pages),
                "form_page_count": 0,
                "current_evidence_depth": "static_form_suggestion_screening",
            },
        )

    invalid_pages = [page for page in pages_with_forms if _form_error_stats(page)["invalid_control_count"] > 0]
    weak_suggestion_pages = [
        page
        for page in invalid_pages
        if _form_error_stats(page)["described_control_count"] < _form_error_stats(page)["invalid_control_count"]
    ]
    invalid_control_count = sum(_form_error_stats(page)["invalid_control_count"] for page in invalid_pages)
    described_control_count = sum(_form_error_stats(page)["described_control_count"] for page in invalid_pages)
    if weak_suggestion_pages:
        return _finding(
            "A46",
            "partial",
            f"{len(weak_suggestion_pages)} completed page(s) exposed invalid-control state without enough "
            "described-control evidence to support correction-suggestion review.",
            "Provide correction suggestions in text when known and safe, including required-field and format guidance.",
            _form_error_locations(weak_suggestion_pages, "form_error_suggestions"),
            confidence=0.72,
            manual_review_reason=(
                "Suggestion adequacy depends on the error type and security/purpose exceptions; dynamic workflow "
                "testing and semantic review are required."
            ),
            metadata={
                "checked_page_count": len(pages),
                "form_page_count": len(pages_with_forms),
                "invalid_control_count": invalid_control_count,
                "described_control_count": described_control_count,
                "affected_page_count": len(weak_suggestion_pages),
                "dynamic_form_probe_pending": True,
                "current_evidence_depth": "static_form_suggestion_screening",
            },
        )
    return _finding(
        "A46",
        "partial",
        f"{len(pages_with_forms)} completed page(s) exposed public forms. Static evidence did not find "
        "an invalid-control state lacking description signals, but correction-suggestion workflows remain untested.",
        "Trigger safe validation states and verify that known corrections are suggested in text where appropriate.",
        _form_error_locations(invalid_pages or pages_with_forms, "form_error_suggestions"),
        confidence=0.6,
        manual_review_reason=(
            "Static markup cannot prove that known correction suggestions are shown for every validation error."
        ),
        metadata={
            "checked_page_count": len(pages),
            "form_page_count": len(pages_with_forms),
            "invalid_control_count": invalid_control_count,
            "described_control_count": described_control_count,
            "affected_page_count": 0,
            "dynamic_form_probe_pending": True,
            "current_evidence_depth": "static_form_suggestion_screening",
        },
    )


def check_l08_under_construction_pages(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "L08",
            "manual",
            "No completed crawl pages were available for under-construction-page checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Site-wide page evidence was unavailable.",
        )

    candidate_pages = [
        page
        for page in pages
        if (page.get("signals") or {}).get("under_construction_indicators")
    ]
    confirmed_pages = [
        page
        for page in candidate_pages
        if any(
            indicator in str((page.get("signals") or {}).get("title") or "").casefold()
            for indicator in ("under construction", "coming soon", "work in progress")
        )
        or int((page.get("signals") or {}).get("word_count") or 0) <= 50
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "under_construction_indicators",
            "value": (page.get("signals") or {}).get("under_construction_indicators") or [],
            "source": "sitewide_lifecycle_check",
        }
        for page in (candidate_pages or pages)
    ]
    crawl_exhausted = _crawl_scope_exhausted(audit_result)
    metadata = {
        "checked_page_count": len(pages),
        "candidate_page_count": len(candidate_pages),
        "confirmed_page_count": len(confirmed_pages),
        "crawl_exhausted": crawl_exhausted,
    }
    if confirmed_pages:
        return _finding(
            "L08",
            "fail",
            f"Under-construction or placeholder evidence was confirmed on {len(confirmed_pages)} "
            f"of {len(pages)} completed crawl page(s).",
            "Remove, complete, archive or unpublish the affected pages and remove public links to them.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    if candidate_pages:
        return _finding(
            "L08",
            "partial",
            f"Under-construction-related text was found on {len(candidate_pages)} page(s), but the context "
            "does not conclusively establish that those pages are incomplete placeholders.",
            "Review the cited pages and remove or complete any actual placeholder pages.",
            locations,
            confidence=0.68,
            manual_review_reason="Keyword evidence requires contextual review before issuing a failure.",
            metadata=metadata,
        )
    if crawl_exhausted:
        return _finding(
            "L08",
            "pass",
            f"No under-construction indicators were found across the exhausted crawl scope of {len(pages)} page(s).",
            "Continue preventing incomplete or placeholder pages from being publicly linked, and run NLP/RAG review before issuing a final pass.",
            locations,
            confidence=0.82,
            manual_review_reason=None,
            metadata=metadata,
        )
    return _finding(
        "L08",
        "partial",
        f"No under-construction indicators were found across {len(pages)} checked page(s), but the crawl "
        "scope was not exhaustive.",
        "Review remaining and excluded URLs before making a complete-site determination.",
        locations,
        confidence=0.72,
        manual_review_reason="No issue was observed, but the complete public-site scope was not exhausted.",
        metadata=metadata,
    )
