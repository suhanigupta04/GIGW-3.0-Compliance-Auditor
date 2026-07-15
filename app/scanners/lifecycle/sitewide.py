from __future__ import annotations

import re
from typing import Any

from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


JUNK_TEXT_MARKERS = ("\ufffd", "\u00e0\u00a4", "\u00e0\u00a5", "\u00e2\u20ac", "\u00c3")
COMMON_SPELLING_ERROR_PATTERNS = {
    "accomodate": "accommodate",
    "adress": "address",
    "availabe": "available",
    "benifit": "benefit",
    "calender": "calendar",
    "certifcate": "certificate",
    "complaince": "compliance",
    "departmant": "department",
    "documant": "document",
    "eligibilty": "eligibility",
    "goverment": "government",
    "governemnt": "government",
    "governmant": "government",
    "informaton": "information",
    "langauge": "language",
    "maintainance": "maintenance",
    "minstry": "ministry",
    "notic": "notice",
    "offical": "official",
    "recieve": "receive",
    "recieved": "received",
    "registraton": "registration",
    "seperate": "separate",
    "sucess": "success",
    "teh": "the",
    "tranfer": "transfer",
    "webiste": "website",
}
REPEATED_ALPHA_RE = re.compile(r"\b[A-Za-z]*([A-Za-z])\1{3,}[A-Za-z]*\b")


def _completed_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        page
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    ]


def _all_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        page
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict)
    ]


def _page_url(page: dict[str, Any]) -> str | None:
    return page.get("final_url") or page.get("requested_url")


def _signals(page: dict[str, Any]) -> dict[str, Any]:
    return page.get("signals") or {}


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
        method=clause.check_method.value,
        automation_level=clause.automation_level.value,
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
            "source": "sitewide_lifecycle_check",
        }
        for page in pages[:100]
    ]


def check_l01_information_architecture(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "L01",
            "manual",
            "No completed crawl pages were available for information-architecture evidence.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Public crawl structure was unavailable.",
        )

    pages_with_nav = [page for page in pages if bool(_signals(page).get("has_nav"))]
    pages_with_sitemap = [page for page in pages if bool(_signals(page).get("has_sitemap_link"))]
    pages_with_search = [page for page in pages if bool(_signals(page).get("has_search"))]
    classified_pages = [
        page
        for page in pages
        if (_signals(page).get("page_classification") or {}).get("page_types")
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "crawl_structure",
            "signal": "information_architecture_signals",
            "value": {
                "has_nav": bool(_signals(page).get("has_nav")),
                "has_sitemap_link": bool(_signals(page).get("has_sitemap_link")),
                "has_search": bool(_signals(page).get("has_search")),
                "page_types": (_signals(page).get("page_classification") or {}).get("page_types") or [],
            },
            "source": "sitewide_lifecycle_check",
        }
        for page in pages[:100]
    ]
    crawl_exhausted = _crawl_scope_exhausted(audit_result)
    missing_core_pages = [
        page
        for page in pages
        if not bool(_signals(page).get("has_nav"))
        or not bool(_signals(page).get("has_search"))
        or not bool(_signals(page).get("has_sitemap_link"))
    ]
    if missing_core_pages:
        status = "fail"
        confidence = 0.78
        manual_review_reason = None
    elif crawl_exhausted and classified_pages:
        status = "pass"
        confidence = 0.72
        manual_review_reason = None
    else:
        status = "partial"
        confidence = 0.64
        manual_review_reason = (
            "Public structure can indicate IA quality but cannot prove planning intent or task taxonomy completeness."
        )
    return _finding(
        "L01",
        status,
        (
            f"The crawl collected {len(pages)} page(s); navigation was observed on {len(pages_with_nav)}, "
            f"search on {len(pages_with_search)}, sitemap links on {len(pages_with_sitemap)}, and "
            f"classified page types on {len(classified_pages)} page(s)."
        ),
        "Review crawl graph, page-type distribution, sitemap coverage, orphan pages and user-task taxonomy before accepting information architecture.",
        locations,
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        metadata={
            "checked_page_count": len(pages),
            "pages_with_nav_count": len(pages_with_nav),
            "pages_with_search_count": len(pages_with_search),
            "pages_with_sitemap_link_count": len(pages_with_sitemap),
            "classified_page_count": len(classified_pages),
            "core_structure_gap_page_count": len(missing_core_pages),
            "crawl_exhausted": crawl_exhausted,
            "current_evidence_depth": "crawl_graph_and_navigation_signal_screening",
        },
    )


def check_l04_availability_performance(audit_result: dict[str, Any]) -> Finding:
    pages = _all_pages(audit_result)
    if not pages:
        return _finding(
            "L04",
            "manual",
            "No crawl request evidence was available for availability/performance checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Request evidence was unavailable.",
        )

    failed_pages = [page for page in pages if page.get("status") != "completed"]
    completed_pages = [page for page in pages if page.get("status") == "completed"]
    response_times = [
        float(page.get("response_time_ms"))
        for page in completed_pages
        if page.get("response_time_ms") is not None
    ]
    slow_pages = [
        page
        for page in completed_pages
        if page.get("response_time_ms") is not None and float(page.get("response_time_ms")) > 5000
    ]
    average_response_time = round(sum(response_times) / len(response_times), 2) if response_times else None
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "http_request",
            "signal": "availability_performance",
            "value": {
                "status": page.get("status"),
                "http_status_code": page.get("http_status_code"),
                "response_time_ms": page.get("response_time_ms"),
                "error": page.get("error"),
            },
            "source": "sitewide_lifecycle_check",
        }
        for page in (failed_pages or slow_pages or completed_pages[:25])
    ]
    if failed_pages or slow_pages:
        status = "fail"
        confidence = 0.78
        manual_review_reason = None
    elif completed_pages and not failed_pages and not slow_pages:
        status = "pass"
        confidence = 0.68
        manual_review_reason = None
    else:
        status = "partial"
        confidence = 0.5
        manual_review_reason = "A single passive crawl cannot prove long-term availability, recovery or scalability."
    return _finding(
        "L04",
        status,
        (
            f"The audit completed {len(completed_pages)} page request(s), recorded {len(failed_pages)} failed page request(s), "
            f"and observed {len(slow_pages)} page(s) above 5000 ms. Average completed response time: "
            f"{average_response_time if average_response_time is not None else 'not available'} ms."
        ),
        "Use production monitoring, uptime records, load testing and repeated performance runs to prove availability, efficiency, recovery and scalability.",
        locations,
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        metadata={
            "checked_page_count": len(pages),
            "completed_page_count": len(completed_pages),
            "failed_page_count": len(failed_pages),
            "slow_page_count": len(slow_pages),
            "average_response_time_ms": average_response_time,
            "current_evidence_depth": "single_run_http_availability_performance",
        },
    )


def check_l06_device_platform_testing(audit_result: dict[str, Any]) -> Finding:
    browser_evidence = audit_result.get("browser_evidence") or {}
    browser_summary = browser_evidence.get("summary") or {}
    observations = [
        observation
        for observation in browser_evidence.get("observations") or []
        if isinstance(observation, dict)
    ]
    engine_observations = [
        observation for observation in observations if observation.get("category") == "browser_engine_coverage"
    ]
    responsive_observations = [
        observation for observation in observations if observation.get("category") == "responsive_layout"
    ]
    completed_engines = sorted(
        {
            str((observation.get("signals") or {}).get("browser_engine") or "unknown")
            for observation in engine_observations
            if observation.get("status") == "evidence_collected"
        }
    )
    overflow_pages = [
        observation
        for observation in responsive_observations
        if (observation.get("signals") or {}).get("overflow_viewports")
    ]
    complete_rendered_scope = bool(
        browser_summary.get("crawl_scope_exhausted")
        and browser_summary.get("all_completed_crawl_pages_rendered")
    )
    locations = [
        {
            "page_url": observation.get("page_url"),
            "evidence_type": "browser_check_target",
            "signal": observation.get("category"),
            "value": observation.get("status"),
            "source": "sitewide_lifecycle_check",
            "metadata": observation.get("signals") or {},
        }
        for observation in (overflow_pages or engine_observations or responsive_observations)[:100]
    ]
    if overflow_pages:
        status = "fail"
        evidence = (
            f"Rendered responsive evidence found overflow on {len(overflow_pages)} page-observation(s), "
            f"with completed browser engines: {', '.join(completed_engines) if completed_engines else 'none'}."
        )
        confidence = 0.84
        manual_review_reason = None
    elif observations and complete_rendered_scope:
        status = "pass"
        evidence = (
            f"Rendered device/platform evidence covered all completed crawl pages with "
            f"{len(engine_observations)} browser-engine observation(s), {len(responsive_observations)} "
            "responsive-layout observation(s), and no responsive overflow signal."
        )
        confidence = 0.82
        manual_review_reason = None
    elif observations:
        status = "partial"
        evidence = (
            f"Rendered device/platform evidence contains {len(engine_observations)} browser-engine observation(s), "
            f"{len(responsive_observations)} responsive-layout observation(s), and completed engines: "
            f"{', '.join(completed_engines) if completed_engines else 'none'}."
        )
        confidence = 0.7
        manual_review_reason = "Browser automation evidence is a sample and cannot prove the full target platform test matrix."
    else:
        status = "partial"
        evidence = "No rendered browser/device evidence was available for this audit run."
        confidence = 0.2
        manual_review_reason = "Browser automation evidence is a sample and cannot prove the full target platform test matrix."
        locations = _scope_locations(
            _completed_pages(audit_result),
            signal="rendered_browser_device_evidence",
            value={"browser_observation_count": 0},
            evidence_type="rendered_browser_scope",
        )
    return _finding(
        "L06",
        status,
        evidence,
        "Run and retain a target browser/device/viewport matrix, including low-bandwidth and assistive technology scenarios where applicable.",
        locations,
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        metadata={
            "browser_observation_count": len(observations),
            "browser_engine_observation_count": len(engine_observations),
            "responsive_observation_count": len(responsive_observations),
            "completed_browser_engines": completed_engines,
            "overflow_observation_count": len(overflow_pages),
            "complete_rendered_public_scope": complete_rendered_scope,
            "current_evidence_depth": "rendered_browser_device_sample",
        },
    )


def _visible_text(page: dict[str, Any]) -> str:
    signals = _signals(page)
    text_parts: list[str] = []
    for key in ("visible_text_sample", "title", "meta_description"):
        value = signals.get(key)
        if value:
            text_parts.append(str(value))
    for heading in signals.get("headings") or []:
        if isinstance(heading, dict) and heading.get("text"):
            text_parts.append(str(heading["text"]))
        elif isinstance(heading, str):
            text_parts.append(heading)
    return " ".join(text_parts)


def _spelling_candidates(page: dict[str, Any]) -> list[dict[str, Any]]:
    text = _visible_text(page)
    lowered = text.lower()
    candidates: list[dict[str, Any]] = []
    for wrong, expected in COMMON_SPELLING_ERROR_PATTERNS.items():
        if re.search(rf"\b{re.escape(wrong)}\b", lowered):
            candidates.append(
                {
                    "type": "common_spelling_pattern",
                    "observed": wrong,
                    "suggested": expected,
                }
            )
    for marker in JUNK_TEXT_MARKERS:
        if marker in text:
            candidates.append(
                {
                    "type": "encoding_or_junk_text_marker",
                    "observed": marker,
                    "suggested": "verify source encoding and Unicode rendering",
                }
            )
    for match in REPEATED_ALPHA_RE.finditer(text):
        candidates.append(
            {
                "type": "repeated_character_pattern",
                "observed": match.group(0),
                "suggested": "review as likely typing or OCR artefact",
            }
        )
        if len(candidates) >= 50:
            break
    return candidates


def check_l09_spelling_quality(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "L09",
            "manual",
            "No completed crawl pages were available for spelling-quality evidence.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Visible text evidence was unavailable.",
        )

    text_pages = [page for page in pages if _visible_text(page).strip()]
    candidate_pages: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for page in text_pages:
        candidates = _spelling_candidates(page)
        if candidates:
            candidate_pages.append((page, candidates))

    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "visible_text_quality",
            "signal": "spelling_error_candidates",
            "value": candidates[:25],
            "source": "sitewide_lifecycle_check",
            "metadata": {
                "visible_text_sample": _visible_text(page)[:500],
            },
        }
        for page, candidates in (candidate_pages or [(page, []) for page in text_pages[:25]])
    ]
    candidate_count = sum(len(candidates) for _, candidates in candidate_pages)
    metadata = {
        "checked_page_count": len(pages),
        "checked_text_page_count": len(text_pages),
        "candidate_page_count": len(candidate_pages),
        "candidate_count": candidate_count,
        "spell_dictionary_review_completed": False,
        "language_specific_spellcheck_completed": False,
        "current_evidence_depth": "visible_text_spelling_candidate_screen",
    }
    if candidate_pages:
        return _finding(
            "L09",
            "fail",
            (
                f"Spelling-quality screening found {candidate_count} candidate issue(s) on "
                f"{len(candidate_pages)} completed text page(s)."
            ),
            "Review the flagged words in page context, correct confirmed mistakes, and add approved proper nouns or scheme names to a project glossary.",
            locations,
            confidence=0.78,
            manual_review_reason=None,
            metadata=metadata,
        )
    return _finding(
        "L09",
        "pass",
        (
            f"Visible text spelling screening ran on {len(text_pages)} completed text page(s) and found no "
            "configured common spelling-error, repeated-character or junk-text markers."
        ),
        "Run language-specific spell checking and reviewer validation before accepting final spelling correctness.",
        locations,
        confidence=0.58,
        manual_review_reason=None,
        metadata=metadata,
    )


def check_l10_unicode_bilingual(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _finding(
            "L10",
            "manual",
            "No completed crawl pages were available for bilingual Unicode checking.",
            "Run the complete audit again after resolving crawl failures.",
            [],
            confidence=0.2,
            manual_review_reason="Language evidence was unavailable.",
        )

    hindi_pages = [page for page in pages if bool(_signals(page).get("hindi_content_present"))]
    language_link_pages = [page for page in pages if int(_signals(page).get("language_link_count") or 0) > 0]
    junk_pages = [
        page
        for page in pages
        if any(marker in str(_signals(page).get("visible_text_sample") or "") for marker in JUNK_TEXT_MARKERS)
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "language_signal",
            "signal": "unicode_bilingual_candidates",
            "value": {
                "hindi_content_present": bool(_signals(page).get("hindi_content_present")),
                "language_link_count": int(_signals(page).get("language_link_count") or 0),
                "language_links": _signals(page).get("language_links") or [],
            },
            "source": "sitewide_lifecycle_check",
        }
        for page in (junk_pages or hindi_pages or language_link_pages or pages[:25])
    ]
    metadata = {
        "checked_page_count": len(pages),
        "hindi_page_count": len(hindi_pages),
        "page_with_language_link_count": len(language_link_pages),
        "junk_text_page_count": len(junk_pages),
        "multilingual_pair_manifest_present": bool(audit_result.get("multilingual_pair_manifest")),
        "current_evidence_depth": "unicode_script_and_language_link_screening",
    }
    if junk_pages:
        return _finding(
            "L10",
            "fail",
            f"Potential junk/mojibake text markers were detected on {len(junk_pages)} completed page(s).",
            "Fix text encoding, ensure Hindi and English versions use Unicode, and rerun bilingual parity checks.",
            locations,
            confidence=0.9,
            metadata=metadata,
        )
    return _finding(
        "L10",
        "pass" if (hindi_pages or language_link_pages) else "partial",
        (
            f"Detected Hindi/Devanagari text on {len(hindi_pages)} page(s) and language-switch/link evidence on "
            f"{len(language_link_pages)} page(s), with no junk marker in visible text samples."
        ),
        "Complete bilingual pair acquisition and compare Hindi/English content parity, spelling and Unicode correctness.",
        locations,
        confidence=0.74 if hindi_pages or language_link_pages else 0.55,
        manual_review_reason=None
        if (hindi_pages or language_link_pages)
        else "Script/link evidence does not prove bilingual content parity or spelling quality.",
        metadata=metadata,
    )
