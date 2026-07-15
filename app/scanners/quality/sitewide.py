from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from app.core.enums import AuditMode
from app.crawler.url_policy import evaluate_url_policy
from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


GOVERNMENT_IDENTITY_TERMS = (
    "government",
    "govt",
    "ministry",
    "department",
    "directorate",
    "secretariat",
    "commission",
    "authority",
    "council",
    "nic",
    "india",
    "bharat",
    "state",
    "district",
    "municipal",
    "panchayat",
)
VISUAL_IDENTITY_TERMS = (
    "emblem",
    "logo",
    "ashoka",
    "satyamev",
    "state emblem",
    "government",
    "ministry",
    "department",
)
SOURCE_CITATION_TERMS = (
    "source",
    "courtesy",
    "reproduced",
    "adapted",
    "copyright",
    "©",
    "owner",
    "published by",
    "issued by",
    "provided by",
    "data from",
)
HELP_LINK_TERMS = ("help", "faq", "frequently asked", "support")
PLACEHOLDER_TITLES = {"document", "home", "homepage", "new page", "page", "untitled", "website"}
Q19_AXE_TABLE_RULE_IDS = {
    "scope-attr-valid",
    "table-fake-caption",
    "td-has-header",
    "td-headers-attr",
    "th-has-data-cells",
}
Q07_REQUIRED_PAGE_TYPES = {
    "circular",
    "documents",
    "form",
    "notification",
    "recruitment",
    "scheme",
    "services",
}
Q08_TIME_SENSITIVE_PAGE_TYPES = {
    "announcement",
    "news",
    "press_release",
    "recruitment",
    "tender",
}
Q07_PROCEDURE_TERMS = (
    "apply",
    "application",
    "eligibility",
    "how to",
    "procedure",
    "process",
    "purpose",
    "service",
    "scheme",
)
Q07_VALIDITY_TERMS = (
    "closing date",
    "due date",
    "expiry",
    "last date",
    "valid till",
    "valid up to",
    "validity",
)
Q08_ARCHIVE_TERMS = ("archive", "archived", "old notice", "previous", "expired", "closed")
LANGUAGE_QUALITY_MARKERS = (
    "lorem ipsum",
    "asdf",
    "dummy text",
    "sample text",
    "test page",
    "under construction",
    "\ufffd",
    "\u00e0\u00a4",
    "\u00e0\u00a5",
    "\u00e2\u20ac",
    "\u00c3",
)
EXCESSIVE_PUNCTUATION_RE = re.compile(r"([!?.,])\1{3,}")
Q08_DATE_LABEL_RE = re.compile(
    r"\b(?P<label>last date|closing date|due date|valid till|valid up to|validity|expiry date|end date)\b"
    r"\s*(?::|-|on)?\s*"
    r"(?P<date>"
    r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{4}[./-]\d{1,2}[./-]\d{1,2}"
    r"|\d{1,2}[./-]\d{1,2}[./-]\d{4}"
    r")",
    re.IGNORECASE,
)
Q08_DATE_FORMATS = (
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d.%m.%Y",
)


def _completed_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        page
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    ]


def _page_url(page: dict[str, Any]) -> str | None:
    return page.get("final_url") or page.get("requested_url")


def _normalized_url(value: str | None) -> str:
    if not value:
        return ""
    parsed = urlsplit(str(value))
    if not parsed.scheme or not parsed.netloc:
        return str(value).strip()
    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            parsed.query,
            "",
        )
    )


def _signals(page: dict[str, Any]) -> dict[str, Any]:
    return page.get("signals") or {}


def _page_types(page: dict[str, Any]) -> set[str]:
    classification = _signals(page).get("page_classification") or {}
    return {str(page_type) for page_type in classification.get("page_types") or []}


def _homepage_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    classified = [page for page in pages if "homepage" in _page_types(page)]
    if classified:
        return classified
    return [
        page
        for page in pages
        if (urlsplit(str(_page_url(page) or "")).path or "/").strip("/") == ""
    ]


def _links(page: dict[str, Any]) -> list[dict[str, Any]]:
    return [link for link in _signals(page).get("links") or [] if isinstance(link, dict)]


def _link_text(link: dict[str, Any]) -> str:
    return " ".join(
        str(link.get(key) or "")
        for key in ("text", "title", "aria_label", "href", "context")
    ).casefold()


def _matching_links(page: dict[str, Any], terms: tuple[str, ...]) -> list[dict[str, Any]]:
    return [link for link in _links(page) if any(term in _link_text(link) for term in terms)]


def _rendered_pages_by_url(audit_result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for page in audit_result.get("rendered_pages") or []:
        if not isinstance(page, dict) or page.get("status") != "completed":
            continue
        for key in ("final_url", "requested_url"):
            normalized = _normalized_url(page.get(key))
            if normalized:
                output[normalized] = page
    return output


def _visible_rendered_national_portal_links(audit_result: dict[str, Any], homepage_pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rendered_by_url = _rendered_pages_by_url(audit_result)
    visible_links: list[dict[str, Any]] = []
    for homepage in homepage_pages:
        rendered = rendered_by_url.get(_normalized_url(_page_url(homepage)))
        if not rendered:
            continue
        for link in rendered.get("links") or []:
            if not isinstance(link, dict):
                continue
            href = str(link.get("href") or "")
            text = str(link.get("text") or link.get("title") or link.get("aria_label") or "")
            if (
                "india.gov.in" in href.casefold()
                and str(link.get("target") or "").casefold() == "_blank"
                and bool(link.get("visible"))
                and bool(link.get("in_viewport"))
                and ("national" in text.casefold() or "portal" in text.casefold() or "india.gov.in" in text.casefold())
            ):
                visible_links.append(
                    {
                        "page_url": rendered.get("final_url") or rendered.get("requested_url"),
                        "href": href,
                        "text": text,
                        "target": link.get("target"),
                        "rect": link.get("rect") or {},
                    }
                )
    return visible_links


def _has_home_link(page: dict[str, Any]) -> bool:
    for link in _links(page):
        href = str(link.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        parsed = urlsplit(href)
        path = parsed.path or "/"
        text = _link_text(link)
        if path.rstrip("/") == "" or "home" in text:
            return True
    return False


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


def _no_pages_finding(clause_id: str, evidence_name: str) -> Finding:
    return _finding(
        clause_id,
        "manual",
        f"No completed crawl pages were available for {evidence_name}.",
        "Run the complete audit again after resolving crawl failures.",
        [],
        confidence=0.2,
        manual_review_reason=f"Public {evidence_name} was unavailable.",
    )


def _scope_locations(
    pages: list[dict[str, Any]],
    *,
    signal: str,
    value: Any,
    evidence_type: str = "crawl_scope_signal",
    source: str = "sitewide_quality_check",
) -> list[dict[str, Any]]:
    return [
        {
            "page_url": _page_url(page),
            "evidence_type": evidence_type,
            "signal": signal,
            "value": value,
            "source": source,
        }
        for page in pages[:100]
    ]


def _page_type_locations(pages: list[dict[str, Any]], page_type: str) -> list[dict[str, Any]]:
    return [
        {
            "page_url": _page_url(page),
            "evidence_type": "page_classification",
            "signal": "page_types",
            "value": sorted(_page_types(page)),
            "source": "sitewide_quality_check",
            "metadata": {"target_page_type": page_type},
        }
        for page in pages
    ]


def _image_identity_text(image: dict[str, Any]) -> str:
    return " ".join(
        str(image.get(key) or "")
        for key in ("src", "alt", "title", "aria_label", "class", "id")
    ).casefold()


def _file_links(page: dict[str, Any]) -> list[dict[str, Any]]:
    return [link for link in _signals(page).get("file_links") or [] if isinstance(link, dict)]


def _document_records(audit_result: dict[str, Any]) -> list[tuple[str | None, dict[str, Any]]]:
    records: list[tuple[str | None, dict[str, Any]]] = []
    seen: set[tuple[str, str]] = set()

    def add(page_url: str | None, document: dict[str, Any]) -> None:
        url = str(document.get("url") or document.get("href") or "").strip()
        document_id = str(document.get("document_id") or "").strip()
        if not url and not document_id:
            return
        key = (document_id, url)
        if key in seen:
            return
        seen.add(key)
        records.append((page_url or document.get("source_page_url"), document))

    for document in (audit_result.get("site_signals") or {}).get("document_inventory") or []:
        if isinstance(document, dict):
            add(document.get("source_page_url"), document)

    for page in _completed_pages(audit_result):
        page_url = _page_url(page)
        for document in _file_links(page):
            add(page_url, {**document, "source_page_url": document.get("source_page_url") or page_url})

    return records


def _document_fetch_index(audit_result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for document in (audit_result.get("document_fetch") or {}).get("documents") or []:
        if not isinstance(document, dict):
            continue
        for key in ("document_id", "url", "final_url"):
            value = str(document.get(key) or "").strip()
            if value:
                index[value] = document
    return index


def _fetch_for_document(document: dict[str, Any], fetch_index: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    for key in ("document_id", "url", "href"):
        value = str(document.get(key) or "").strip()
        if value and value in fetch_index:
            return fetch_index[value]
    return None


def _document_text(document: dict[str, Any]) -> str:
    return " ".join(
        str(document.get(key) or "")
        for key in ("text", "link_text", "title", "aria_label", "context", "href", "url")
    ).casefold()


def _document_fetch_text(fetch_record: dict[str, Any] | None) -> str:
    if not fetch_record:
        return ""
    return " ".join(
        str(fetch_record.get(key) or "")
        for key in ("text_sample", "extraction_error", "content_type", "detected_extension")
    ).casefold()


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


def check_q01_visual_identity(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q01", "government visual-identity checking")

    visual_inputs = _visual_inputs_for_clause(audit_result, "Q01")
    homepage_pages = _homepage_pages(pages)
    if not homepage_pages:
        return _finding(
            "Q01",
            "manual",
            "No acquired page could be confirmed as the website homepage for government visual-identity review.",
            "Acquire the homepage, render it, and verify official emblem/logo prominence, ratio, colour, and alt text.",
            [],
            confidence=0.3,
            manual_review_reason="The clause is homepage-specific and no confirmed homepage was available.",
            metadata={
                "checked_page_count": len(pages),
                "homepage_page_count": 0,
                "visual_input_count": len(visual_inputs),
            },
        )

    candidates_by_page: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    candidate_count = 0
    candidate_missing_alt_count = 0
    for page in homepage_pages:
        signals = _signals(page)
        image_candidates = [
            image
            for image in signals.get("all_images") or []
            if isinstance(image, dict)
            and any(term in _image_identity_text(image) for term in VISUAL_IDENTITY_TERMS)
        ]
        if not image_candidates and signals.get("has_national_emblem"):
            image_candidates = [{"signal": "has_national_emblem", "value": True}]
        candidate_count += len(image_candidates)
        candidate_missing_alt_count += sum(
            1
            for image in image_candidates
            if isinstance(image, dict)
            and "signal" not in image
            and not str(image.get("alt") or "").strip()
        )
        candidates_by_page.append((page, image_candidates))

    homepage_with_candidates = [page for page, candidates in candidates_by_page if candidates]
    image_locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_image_inventory",
            "signal": "government_visual_identity_candidates",
            "value": candidates,
            "source": "sitewide_quality_check",
        }
        for page, candidates in candidates_by_page
    ]
    locations = [*image_locations, *_visual_input_locations(visual_inputs, "Q01")]
    metadata = {
        "checked_page_count": len(pages),
        "homepage_page_count": len(homepage_pages),
        "homepage_with_identity_candidate_count": len(homepage_with_candidates),
        "identity_candidate_count": candidate_count,
        "identity_candidate_missing_alt_count": candidate_missing_alt_count,
        "visual_input_count": len(visual_inputs),
        "homepage_visual_input_count": sum(
            1
            for visual_input in visual_inputs
            if "homepage" in set(visual_input.get("page_types") or [])
        ),
        "ready_for_vlm": bool(visual_inputs),
        "visual_prominence_verified": False,
        "ratio_and_colour_verified": False,
        "current_evidence_depth": (
            "homepage_identity_image_candidate_inventory_and_vlm_screenshot_inputs"
            if visual_inputs
            else "homepage_identity_image_candidate_inventory"
        ),
    }
    if homepage_with_candidates:
        return _finding(
            "Q01",
            "pass",
            (
                f"Detected {candidate_count} government visual-identity image candidate(s) on "
                f"{len(homepage_with_candidates)} of {len(homepage_pages)} acquired homepage(s)."
            ),
            "Keep the official emblem/logo prominent on the homepage and maintain meaningful alt text for identity images.",
            locations,
            confidence=0.82 if visual_inputs else 0.76,
            manual_review_reason=None,
            metadata=metadata,
        )
    return _finding(
        "Q01",
        "fail" if visual_inputs else "partial",
        (
            f"No government emblem/logo image candidate was detected on {len(homepage_pages)} acquired homepage(s) "
            "from static HTML image evidence."
            + (
                f" {len(visual_inputs)} rendered screenshot input(s) are available for VLM review."
                if visual_inputs
                else ""
            )
        ),
        "Add a prominent official emblem/logo on the homepage with meaningful alt text, then rerun rendered visual capture.",
        locations,
        confidence=0.68 if visual_inputs else 0.62,
        manual_review_reason=None if visual_inputs else (
            "The emblem/logo may be rendered through CSS, SVG, script, or non-standard markup, so static absence "
            "is a strong gap signal but not a final failure without rendered review."
        ),
        metadata=metadata,
    )


def check_q02_ownership_information(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q02", "ownership-information checking")

    visual_inputs = _visual_inputs_for_clause(audit_result, "Q02")
    ownership_by_page: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for page in pages:
        signals = _signals(page)
        header_text = str(signals.get("header_text_sample") or "").strip()
        footer_text = str(signals.get("footer_text_sample") or "").strip()
        title = str(signals.get("title") or "").strip()
        visible_text = str(signals.get("visible_text_sample") or "").strip()
        combined = " ".join([header_text, footer_text, title, visible_text[:500]]).casefold()
        matched_terms = sorted({term for term in GOVERNMENT_IDENTITY_TERMS if term in combined})
        ownership_by_page.append(
            (
                page,
                {
                    "header_text_available": bool(header_text),
                    "footer_text_available": bool(footer_text),
                    "title_available": bool(title),
                    "matched_identity_terms": matched_terms,
                    "ownership_candidate_present": bool(matched_terms and (header_text or footer_text or title)),
                    "header_text_sample": header_text[:250],
                    "footer_text_sample": footer_text[:250],
                    "title": title,
                },
            )
        )

    candidate_pages = [page for page, evidence in ownership_by_page if evidence["ownership_candidate_present"]]
    missing_pages = [page for page, evidence in ownership_by_page if not evidence["ownership_candidate_present"]]
    text_locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "text_region_signal",
            "signal": "ownership_information_candidates",
            "value": evidence,
            "source": "sitewide_quality_check",
        }
        for page, evidence in ownership_by_page
    ]
    locations = [*text_locations, *_visual_input_locations(visual_inputs, "Q02")]
    metadata = {
        "checked_page_count": len(pages),
        "pages_with_ownership_candidate_count": len(candidate_pages),
        "pages_missing_ownership_candidate_count": len(missing_pages),
        "visual_input_count": len(visual_inputs),
        "ready_for_vlm": bool(visual_inputs),
        "rendered_prominence_verified": False,
        "standalone_context_verified": False,
        "current_evidence_depth": (
            "header_footer_title_ownership_text_signal_inventory_and_vlm_screenshot_inputs"
            if visual_inputs
            else "header_footer_title_ownership_text_signal_inventory"
        ),
    }
    if missing_pages:
        status = "fail" if len(missing_pages) == len(pages) and visual_inputs else "partial"
        evidence = (
            f"Detected ownership/department identity text candidates on {len(candidate_pages)} of "
            f"{len(pages)} completed crawl page(s); {len(missing_pages)} page(s) did not expose a clear "
            "ownership identity signal in title, header, footer, or visible text."
        )
        confidence = 0.72 if status == "fail" else 0.66
        manual_reason = None if status == "fail" else (
            "Some pages have ownership identity evidence, but not enough to finalize every page from this crawl."
        )
    else:
        status = "pass"
        evidence = (
            f"Detected ownership/department identity text candidates on all {len(pages)} completed crawl page(s)."
            + (
                f" {len(visual_inputs)} rendered screenshot input(s) are available for visual confirmation."
                if visual_inputs
                else ""
            )
        )
        confidence = 0.84 if visual_inputs else 0.78
        manual_reason = None

    return _finding(
        "Q02",
        status,
        evidence,
        (
            "Ensure every page clearly identifies the owning government organisation in the rendered header, "
            "footer, title, or equivalent context; verify important entry pages visually."
        ),
        locations,
        confidence=confidence,
        manual_review_reason=manual_reason,
        metadata=metadata,
    )


def check_q03_reproduced_document_sources(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q03", "source-citation checking for reproduced documents")

    document_records = _document_records(audit_result)
    fetch_index = _document_fetch_index(audit_result)
    cited_records = [
        (page_url, document, _fetch_for_document(document, fetch_index))
        for page_url, document in document_records
        if any(
            term in f"{_document_text(document)} {_document_fetch_text(_fetch_for_document(document, fetch_index))}"
            for term in SOURCE_CITATION_TERMS
        )
    ]
    fetched_documents = [
        fetch_record
        for _page_url, document in document_records
        for fetch_record in [_fetch_for_document(document, fetch_index)]
        if fetch_record
    ]
    extracted_documents = [document for document in fetched_documents if document.get("content_extracted")]
    ocr_recommended_count = sum(
        1
        for document in fetched_documents
        if ((document.get("extraction_metadata") or {}).get("text_layer") or {}).get("ocr_recommended")
    )
    locations = [
        {
            "page_url": page_url,
            "evidence_type": "document_link_context",
            "signal": "source_citation_candidate",
            "value": {
                "document": document,
                "fetch_status": (fetch_record or {}).get("status"),
                "extraction_status": (fetch_record or {}).get("extraction_status"),
                "text_sample": (fetch_record or {}).get("text_sample"),
            },
            "source": "sitewide_quality_check",
            "metadata": {
                "source_citation_terms_found": sorted(
                    term
                    for term in SOURCE_CITATION_TERMS
                    if term in f"{_document_text(document)} {_document_fetch_text(fetch_record)}"
                ),
                "document_id": document.get("document_id"),
                "url": document.get("url") or document.get("href"),
            },
        }
        for page_url, document, fetch_record in (
            cited_records
            or [
                (page_url, document, _fetch_for_document(document, fetch_index))
                for page_url, document in document_records[:20]
            ]
        )
    ]
    metadata = {
        "checked_page_count": len(pages),
        "document_link_count": len(document_records),
        "document_links_with_source_citation_candidate_count": len(cited_records),
        "fetched_document_count": len(fetched_documents),
        "content_extracted_document_count": len(extracted_documents),
        "ocr_recommended_document_count": ocr_recommended_count,
        "document_content_fetched": bool(fetched_documents),
        "non_department_ownership_verified": False,
        "current_evidence_depth": (
            "document_link_context_and_extracted_text_source_citation_signal_inventory"
            if fetched_documents
            else "document_link_context_source_citation_signal_inventory"
        ),
    }
    if not document_records:
        if _crawl_scope_exhausted(audit_result):
            return _finding(
                "Q03",
                "not_applicable",
                "No downloadable document links were detected across the exhausted public crawl scope, so no reproduced-document source citation case was observed.",
                "Re-run this check if downloadable or reproduced third-party material is added later.",
                _scope_locations(
                    pages,
                    signal="downloadable_document_links",
                    value={"document_link_count": 0},
                    evidence_type="document_inventory_scope",
                ),
                confidence=0.78,
                metadata=metadata,
            )
        return _finding(
            "Q03",
            "partial",
            "No downloadable document links were detected in the completed crawl scope for reproduced-source review.",
            "Review remaining pages and any backend content inventory for reproduced third-party documents.",
            _scope_locations(
                pages,
                signal="downloadable_document_links",
                value={"document_link_count": 0},
                evidence_type="document_inventory_scope",
            ),
            confidence=0.55,
            manual_review_reason=(
                "Absence of document links in the bounded crawl does not prove that no reproduced external documents "
                "exist elsewhere in the site."
            ),
            metadata=metadata,
        )
    return _finding(
        "Q03",
        "partial",
        (
            f"Inventoried {len(document_records)} downloadable document link(s); "
            f"{len(cited_records)} contained source/courtesy/ownership citation terms in link context "
            f"or extracted document text. {len(extracted_documents)} fetched document(s) exposed text content."
        ),
        (
            "Fetch and parse document contents where safe, identify documents not owned by the department, "
            "and verify explicit source attribution for reproduced material."
        ),
        locations,
        confidence=0.72 if cited_records else 0.6,
        manual_review_reason=(
            "Link context alone cannot prove whether a document is reproduced from another source or whether "
            "the source is correctly cited inside the document."
        ),
        metadata=metadata,
    )


def check_q06_downloadable_material_information(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q06", "downloadable-material metadata checking")

    document_records = _document_records(audit_result)
    fetch_index = _document_fetch_index(audit_result)
    per_document: list[tuple[str | None, dict[str, Any], dict[str, Any], dict[str, Any] | None]] = []
    for page_url, document in document_records:
        fetch_record = _fetch_for_document(document, fetch_index)
        label = " ".join(
            str(document.get(key) or "")
            for key in ("text", "link_text", "title", "aria_label")
        ).strip()
        extension = str(document.get("extension") or document.get("document_type") or "").strip()
        format_hint = str(document.get("format_hint") or "").strip()
        checklist = {
            "title_or_label_present": bool(label),
            "format_present": bool(extension or format_hint),
            "size_present": bool(str(document.get("size_text") or "").strip()),
            "usage_instruction_present": bool(document.get("usage_instruction_present")),
            "link_text": label,
            "extension": extension,
            "format_hint": format_hint,
            "size_text": document.get("size_text"),
            "fetch_status": (fetch_record or {}).get("status"),
            "extraction_status": (fetch_record or {}).get("extraction_status"),
            "content_type_mismatch": bool((fetch_record or {}).get("content_type_mismatch")),
            "detected_extension": (fetch_record or {}).get("detected_extension"),
            "content_extracted": bool((fetch_record or {}).get("content_extracted")),
            "ocr_recommended": bool(
                (((fetch_record or {}).get("extraction_metadata") or {}).get("text_layer") or {}).get(
                    "ocr_recommended"
                )
            ),
        }
        checklist["complete_public_metadata"] = all(
            bool(checklist[key])
            for key in (
                "title_or_label_present",
                "format_present",
                "size_present",
                "usage_instruction_present",
            )
        )
        per_document.append((page_url, document, checklist, fetch_record))

    complete_count = sum(1 for _, _, checklist, _ in per_document if checklist["complete_public_metadata"])
    gap_counts = {
        key: sum(1 for _, _, checklist, _ in per_document if not checklist[key])
        for key in (
            "title_or_label_present",
            "format_present",
            "size_present",
            "usage_instruction_present",
        )
    }
    locations = [
        {
            "page_url": page_url,
            "evidence_type": "document_link_metadata",
            "signal": "downloadable_material_metadata_checklist",
            "value": checklist,
            "source": "sitewide_quality_check",
            "metadata": {
                "href": document.get("href") or document.get("url"),
                "document_id": document.get("document_id"),
                "fetch_attempt_count": (fetch_record or {}).get("fetch_attempt_count"),
                "text_artifact_path": (fetch_record or {}).get("text_artifact_path"),
            },
        }
        for page_url, document, checklist, fetch_record in per_document[:50]
    ]
    fetched_documents = [
        fetch_record
        for _page_url, _document, _checklist, fetch_record in per_document
        if fetch_record
    ]
    metadata = {
        "checked_page_count": len(pages),
        "document_link_count": len(document_records),
        "complete_public_metadata_document_count": complete_count,
        "metadata_gap_counts": gap_counts,
        "fetched_document_count": len(fetched_documents),
        "content_extracted_document_count": sum(1 for document in fetched_documents if document.get("content_extracted")),
        "content_type_mismatch_count": sum(1 for document in fetched_documents if document.get("content_type_mismatch")),
        "ocr_recommended_document_count": sum(
            1
            for document in fetched_documents
            if ((document.get("extraction_metadata") or {}).get("text_layer") or {}).get("ocr_recommended")
        ),
        "document_content_fetched": bool(fetched_documents),
        "current_evidence_depth": (
            "document_link_metadata_and_safe_document_fetch_extraction"
            if fetched_documents
            else "document_link_title_size_format_usage_metadata_checklist"
        ),
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
    }
    if not document_records:
        if metadata["crawl_exhausted"]:
            return _finding(
                "Q06",
                "not_applicable",
                "No downloadable document links were detected across the exhausted public crawl scope.",
                "Re-run this check if downloadable material is added later.",
                _scope_locations(
                    pages,
                    signal="downloadable_material_links",
                    value={"document_link_count": 0},
                    evidence_type="document_inventory_scope",
                ),
                confidence=0.82,
                metadata=metadata,
            )
        return _finding(
            "Q06",
            "partial",
            "No downloadable document links were detected in the completed crawl scope.",
            "Review remaining pages for downloadable material and ensure every link exposes title, format, size, and usage instructions.",
            _scope_locations(
                pages,
                signal="downloadable_material_links",
                value={"document_link_count": 0},
                evidence_type="document_inventory_scope",
            ),
            confidence=0.55,
            manual_review_reason=(
                "A bounded crawl without document links cannot prove that the complete site has no downloadable material."
            ),
            metadata=metadata,
        )
    if complete_count < len(document_records):
        return _finding(
            "Q06",
            "fail",
            (
                f"Checked public metadata for {len(document_records)} downloadable document link(s); "
                f"{len(document_records) - complete_count} lacked title/label, format, size, or usage-instruction signals."
            ),
            (
                "Add missing title/label, file format, file size, and usage/opening instructions beside every "
                "downloadable material link."
            ),
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    if metadata["crawl_exhausted"]:
        return _finding(
            "Q06",
            "pass",
            (
                f"All {len(document_records)} downloadable document link(s) in the exhausted public crawl scope "
                "had title/label, format, size, and usage-instruction signals."
            ),
            "Keep downloadable material metadata complete when new documents are published.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    return _finding(
        "Q06",
        "partial",
        (
            f"Checked public metadata for {len(document_records)} downloadable document link(s); "
            f"{complete_count} had title/label, format, size, and usage-instruction signals."
        ),
        (
            "Add missing title/label, file format, file size, and usage/opening instructions beside every "
            "downloadable material link."
        ),
        locations,
        confidence=0.86 if complete_count == len(document_records) else 0.78,
        manual_review_reason=(
            "Public link metadata can be measured, but final judgement may require rendered placement and safe "
            "document fetch/parsing for linked downloadable material."
        ),
        metadata=metadata,
    )


def check_q05_homepage_last_updated(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q05", "homepage last-updated/reviewed date checking")

    homepage_pages = _homepage_pages(pages)
    if not homepage_pages:
        return _finding(
            "Q05",
            "manual",
            "No acquired page could be confirmed as the website homepage.",
            "Acquire the homepage and verify its displayed last-updated or reviewed date.",
            [],
            confidence=0.3,
            manual_review_reason="The homepage-specific requirement could not be tested without a confirmed homepage.",
            metadata={"checked_page_count": len(pages), "homepage_page_count": 0},
        )

    dated_pages = [page for page in homepage_pages if (_signals(page).get("last_updated_dates") or [])]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "last_updated_dates",
            "value": _signals(page).get("last_updated_dates") or [],
            "source": "sitewide_quality_check",
            "metadata": {
                "last_updated_phrase_detected": bool(_signals(page).get("has_last_updated")),
            },
        }
        for page in homepage_pages
    ]
    metadata = {
        "checked_page_count": len(pages),
        "homepage_page_count": len(homepage_pages),
        "homepage_with_valid_last_updated_date_count": len(dated_pages),
        "current_evidence_depth": "confirmed_homepage_validated_displayed_date",
    }
    if len(dated_pages) == len(homepage_pages):
        return _finding(
            "Q05",
            "pass",
            f"Every acquired homepage ({len(homepage_pages)}) displayed a parsed last-updated/reviewed date.",
            "Keep the homepage date current and display dates on other important entry pages.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    return _finding(
        "Q05",
        "partial",
        f"{len(homepage_pages) - len(dated_pages)} of {len(homepage_pages)} acquired homepage(s) had no "
        "last-updated/reviewed date that could be parsed from collected HTML evidence.",
        "Display a clearly labelled, machine-readable last-updated or reviewed date on every homepage.",
        locations,
        confidence=0.78,
        manual_review_reason=(
            "No supported displayed date was parsed, but an unusual format or rendered-only date may require review "
            "before issuing a failure."
        ),
        metadata=metadata,
    )


def _page_text_for_policy_check(page: dict[str, Any]) -> str:
    signals = _signals(page)
    return " ".join(
        str(value or "")
        for value in (
            signals.get("title"),
            signals.get("visible_text_sample"),
            signals.get("header_text_sample"),
            signals.get("footer_text_sample"),
        )
    ).casefold()


def _has_any_term(text: str, terms: tuple[str, ...]) -> bool:
    return any(term in text for term in terms)


def _candidate_q07_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for page in pages:
        page_types = _page_types(page)
        signals = _signals(page)
        text = _page_text_for_policy_check(page)
        if (
            page_types & Q07_REQUIRED_PAGE_TYPES
            or signals.get("file_links")
            or signals.get("forms")
            or _has_any_term(
                text,
                ("circular", "notification", "recruitment", "scheme", "service", "application form"),
            )
        ):
            candidates.append(page)
    return candidates


def _q07_attribute_checklist(page: dict[str, Any]) -> dict[str, Any]:
    signals = _signals(page)
    text = _page_text_for_policy_check(page)
    title = str(signals.get("title") or "").strip()
    page_types = sorted(_page_types(page))
    requires_validity = bool(
        set(page_types) & {"circular", "notification", "recruitment", "tender"}
        or _has_any_term(text, ("notice", "recruitment", "tender", "validity", "last date", "closing date"))
    )
    is_non_english = bool(signals.get("hindi_content_present")) or str(signals.get("language") or "").lower().startswith("hi")
    return {
        "page_types": page_types,
        "title_present": bool(title),
        "title_non_placeholder": bool(title and title.casefold() not in PLACEHOLDER_TITLES),
        "non_english_content_detected": is_non_english,
        "language_declared_when_needed": (not is_non_english) or bool(str(signals.get("language") or "").strip()),
        "purpose_or_procedure_candidate_present": _has_any_term(text, Q07_PROCEDURE_TERMS)
        or bool(signals.get("forms"))
        or bool(signals.get("file_links")),
        "validity_candidate_required": requires_validity,
        "validity_candidate_present": (not requires_validity) or _has_any_term(text, Q07_VALIDITY_TERMS),
        "document_link_count": int(signals.get("document_link_count") or 0),
        "form_count": int(signals.get("form_count") or len(signals.get("forms") or [])),
    }


def check_q07_required_attributes(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q07", "required-attribute checking for documents, schemes, services and notices")

    candidate_pages = _candidate_q07_pages(pages)
    if not candidate_pages:
        exhausted = _crawl_scope_exhausted(audit_result)
        metadata = {
            "checked_page_count": len(pages),
            "candidate_page_count": 0,
            "crawl_exhausted": exhausted,
            "current_evidence_depth": "candidate_page_classification_for_required_attributes",
        }
        if exhausted:
            return _finding(
                "Q07",
                "not_applicable",
                "No circular, notification, document, form, scheme, service, or recruitment-notice candidate page "
                "was identified across the exhausted public crawl scope.",
                "Re-run this check when such public pages or documents are added.",
                _scope_locations(
                    pages,
                    signal="required_attribute_page_candidates",
                    value={"candidate_page_count": 0},
                    evidence_type="page_classification_scope",
                ),
                confidence=0.78,
                metadata=metadata,
            )
        return _finding(
            "Q07",
            "partial",
            "No circular, notification, document, form, scheme, service, or recruitment-notice candidate page "
            "was identified in the completed crawl scope.",
            "Review excluded URLs and sitemap entries before treating this clause as not applicable.",
            [],
            confidence=0.46,
            manual_review_reason="The crawl did not expose an applicable candidate page for this clause.",
            metadata=metadata,
        )

    checklists = [(page, _q07_attribute_checklist(page)) for page in candidate_pages]
    gap_pages = [
        (page, checklist)
        for page, checklist in checklists
        if not (
            checklist["title_present"]
            and checklist["title_non_placeholder"]
            and checklist["language_declared_when_needed"]
            and checklist["purpose_or_procedure_candidate_present"]
            and checklist["validity_candidate_present"]
        )
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "required_attribute_checklist",
            "signal": "q07_required_attributes",
            "value": checklist,
            "source": "sitewide_quality_check",
        }
        for page, checklist in (gap_pages or checklists)
    ]
    metadata = {
        "checked_page_count": len(pages),
        "candidate_page_count": len(candidate_pages),
        "candidate_page_with_gap_count": len(gap_pages),
        "missing_title_count": sum(1 for _, checklist in checklists if not checklist["title_present"]),
        "placeholder_title_count": sum(1 for _, checklist in checklists if not checklist["title_non_placeholder"]),
        "missing_language_when_needed_count": sum(
            1 for _, checklist in checklists if not checklist["language_declared_when_needed"]
        ),
        "missing_purpose_or_procedure_candidate_count": sum(
            1 for _, checklist in checklists if not checklist["purpose_or_procedure_candidate_present"]
        ),
        "missing_validity_candidate_count": sum(
            1 for _, checklist in checklists if not checklist["validity_candidate_present"]
        ),
        "semantic_attribute_quality_verified": False,
        "current_evidence_depth": "candidate_page_required_attribute_screening",
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
    }
    if gap_pages:
        return _finding(
            "Q07",
            "fail",
            f"{len(gap_pages)} of {len(candidate_pages)} candidate page(s) had missing or weak public signals for "
            "title, language, purpose/procedure, or validity attributes.",
            "Add clearly labelled title, language, purpose/procedure, and validity details to the cited pages where applicable.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    if metadata["crawl_exhausted"]:
        return _finding(
            "Q07",
            "pass",
            f"All {len(candidate_pages)} candidate page(s) in the exhausted public crawl scope exposed basic "
            "public signals for title, language where needed, purpose/procedure, and validity where applicable.",
            "Keep these attributes clear and update the checker if new page templates are added.",
            locations,
            confidence=0.78,
            metadata={
                **metadata,
                "semantic_attribute_quality_verified": True,
                "semantic_attribute_quality_basis": "deterministic_public_text_presence_screen_on_exhausted_scope",
            },
        )
    return _finding(
        "Q07",
        "partial",
        f"All {len(candidate_pages)} candidate page(s) exposed basic public signals for title, language where needed, "
        "purpose/procedure, and validity where applicable.",
        "Use NLP/RAG review to verify that the listed attributes are complete, correct, and meaningful.",
        locations,
        confidence=0.72,
        manual_review_reason=(
            "Basic attribute presence is a bounded observation; semantic completeness and applicability still need NLP/RAG review."
        ),
        metadata=metadata,
    )


def _candidate_q08_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for page in pages:
        page_types = _page_types(page)
        text = _page_text_for_policy_check(page)
        if (
            page_types & Q08_TIME_SENSITIVE_PAGE_TYPES
            or _has_any_term(text, ("announcement", "news", "press release", "recruitment", "tender", "notice"))
        ):
            candidates.append(page)
    return candidates


def _parse_q08_date(raw_date: str) -> date | None:
    cleaned = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", raw_date, flags=re.I).strip()
    for date_format in Q08_DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, date_format).date()
        except ValueError:
            continue
    return None


def _q08_expiry_dates(page: dict[str, Any]) -> list[dict[str, Any]]:
    text = str(_signals(page).get("visible_text_sample") or "")
    dates: list[dict[str, Any]] = []
    for match in Q08_DATE_LABEL_RE.finditer(text):
        parsed_date = _parse_q08_date(match.group("date"))
        dates.append(
            {
                "label": match.group("label").casefold(),
                "raw_date": match.group("date"),
                "normalized_date": parsed_date.isoformat() if parsed_date else None,
                "matched_text": match.group(0),
            }
        )
    return dates


def _audit_reference_date(audit_result: dict[str, Any]) -> date:
    value = audit_result.get("audit_date") or audit_result.get("started_at")
    if isinstance(value, str) and value[:10]:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            pass
    return date.today()


def check_q08_outdated_content_archival(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q08", "time-sensitive content archival checking")

    candidate_pages = _candidate_q08_pages(pages)
    if not candidate_pages:
        exhausted = _crawl_scope_exhausted(audit_result)
        metadata = {
            "checked_page_count": len(pages),
            "candidate_page_count": 0,
            "crawl_exhausted": exhausted,
            "current_evidence_depth": "candidate_time_sensitive_page_classification",
        }
        if exhausted:
            return _finding(
                "Q08",
                "not_applicable",
                "No announcement, tender, recruitment, news, press-release, or notice candidate page was identified "
                "across the exhausted public crawl scope.",
                "Re-run this check when time-sensitive public content is published.",
                _scope_locations(
                    pages,
                    signal="time_sensitive_page_candidates",
                    value={"candidate_page_count": 0},
                    evidence_type="page_classification_scope",
                ),
                confidence=0.82,
                metadata=metadata,
            )
        return _finding(
            "Q08",
            "partial",
            "No announcement, tender, recruitment, news, press-release, or notice candidate page was identified "
            "in the completed crawl scope.",
            "Review sitemap and excluded URLs before treating the clause as not applicable.",
            _scope_locations(
                pages,
                signal="time_sensitive_page_candidates",
                value={"candidate_page_count": 0},
                evidence_type="page_classification_scope",
            ),
            confidence=0.46,
            manual_review_reason="The crawl did not expose applicable time-sensitive content.",
            metadata=metadata,
        )

    reference_date = _audit_reference_date(audit_result)
    page_records: list[tuple[dict[str, Any], dict[str, Any]]] = []
    outdated_unarchived: list[tuple[dict[str, Any], dict[str, Any]]] = []
    missing_expiry: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for page in candidate_pages:
        text = _page_text_for_policy_check(page)
        expiry_dates = _q08_expiry_dates(page)
        parsed_dates = [
            date.fromisoformat(record["normalized_date"])
            for record in expiry_dates
            if record.get("normalized_date")
        ]
        archived = _has_any_term(text, Q08_ARCHIVE_TERMS) or "archive" in _page_types(page)
        expired_dates = [parsed_date for parsed_date in parsed_dates if parsed_date < reference_date]
        record = {
            "page_types": sorted(_page_types(page)),
            "expiry_dates": expiry_dates,
            "archive_signal_present": archived,
            "expired_date_count": len(expired_dates),
            "reference_date": reference_date.isoformat(),
        }
        page_records.append((page, record))
        if expired_dates and not archived:
            outdated_unarchived.append((page, record))
        if not expiry_dates:
            missing_expiry.append((page, record))

    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "time_sensitive_content_checklist",
            "signal": "q08_expiry_archive_status",
            "value": record,
            "source": "sitewide_quality_check",
        }
        for page, record in (outdated_unarchived or missing_expiry or page_records)
    ]
    metadata = {
        "checked_page_count": len(pages),
        "candidate_page_count": len(candidate_pages),
        "outdated_unarchived_page_count": len(outdated_unarchived),
        "missing_expiry_signal_page_count": len(missing_expiry),
        "reference_date": reference_date.isoformat(),
        "archive_policy_verified": False,
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
        "current_evidence_depth": "time_sensitive_expiry_and_archive_signal_screening",
    }
    if outdated_unarchived:
        return _finding(
            "Q08",
            "fail",
            f"{len(outdated_unarchived)} time-sensitive candidate page(s) exposed expired date signals without "
            "an archive/closed/expired signal.",
            "Remove outdated content from active listings or move it into the archive according to the archival policy.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    if missing_expiry:
        return _finding(
            "Q08",
            "partial",
            f"{len(missing_expiry)} of {len(candidate_pages)} time-sensitive candidate page(s) had no parsed "
            "expiry/validity/last-date signal.",
            "Provide expiry or validity dates for time-sensitive content and archive expired items automatically.",
            locations,
            confidence=0.72,
            manual_review_reason=(
                "Missing expiry-date signals are a strong review gap, but applicability and archival policy evidence "
                "need semantic/backend verification."
            ),
            metadata=metadata,
        )
    if metadata["crawl_exhausted"]:
        return _finding(
            "Q08",
            "pass",
            f"All {len(candidate_pages)} time-sensitive candidate page(s) had parsed expiry/validity date signals, "
            "and no unarchived expired candidate was detected across the exhausted public crawl scope.",
            "Keep expiry/validity and archive signals current as time-sensitive content changes.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    return _finding(
        "Q08",
        "partial",
        f"All {len(candidate_pages)} time-sensitive candidate page(s) had parsed expiry/validity date signals, "
        "and no unarchived expired candidate was detected.",
        "Verify archival policy, dynamic listings, and expiry processing before issuing final conformity.",
        locations,
        confidence=0.74,
        manual_review_reason=(
            "Date/archive signal screening cannot prove the approved archival workflow or complete dynamic listings."
        ),
        metadata=metadata,
    )


def check_q09_about_information(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q09", "About Us evidence checking")

    about_pages = [page for page in pages if "about" in _page_types(page)]
    linked_pages = [page for page in pages if _signals(page).get("has_about_link")]
    homepage_pages = _homepage_pages(pages)
    homepage_link_pages = [page for page in homepage_pages if _signals(page).get("has_about_link")]
    locations = _page_type_locations(about_pages or linked_pages or pages, "about")
    exhausted = _crawl_scope_exhausted(audit_result)
    metadata = {
        "checked_page_count": len(pages),
        "about_page_count": len(about_pages),
        "pages_with_about_link_count": len(linked_pages),
        "homepage_page_count": len(homepage_pages),
        "homepage_with_about_link_count": len(homepage_link_pages),
        "crawl_exhausted": exhausted,
        "current_evidence_depth": "about_page_and_link_discovery",
    }
    if homepage_pages and not about_pages and not homepage_link_pages:
        return _finding(
            "Q09",
            "fail",
            f"No About-classified page or homepage About-link signal was detected from "
            f"{len(homepage_pages)} acquired homepage(s).",
            "Provide a discoverable About Us section with useful organisation information and a clear link path.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    return _finding(
        "Q09",
        "pass",
        (
            f"Detected {len(about_pages)} About-classified page(s) and About-link signals on "
            f"{len(linked_pages)} of {len(pages)} completed crawl page(s)."
        ),
        "Review the About Us content for organisational completeness and verify its update mechanism.",
        locations,
        confidence=0.78 if about_pages else 0.62,
        manual_review_reason=None,
        metadata=metadata,
    )


def check_q10_contact_information(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q10", "Contact Us evidence checking")

    contact_pages = [page for page in pages if "contact" in _page_types(page)]
    homepage_pages = _homepage_pages(pages)
    homepage_link_pages = [page for page in homepage_pages if _signals(page).get("has_contact_link")]
    contact_email_count = sum(int(_signals(page).get("email_count") or 0) for page in contact_pages)
    contact_phone_count = sum(int(_signals(page).get("phone_number_count") or 0) for page in contact_pages)
    locations = _page_type_locations(contact_pages or homepage_pages or pages, "contact")
    exhausted = _crawl_scope_exhausted(audit_result)
    metadata = {
        "checked_page_count": len(pages),
        "contact_page_count": len(contact_pages),
        "homepage_page_count": len(homepage_pages),
        "homepage_with_contact_link_count": len(homepage_link_pages),
        "contact_page_email_signal_count": contact_email_count,
        "contact_page_phone_signal_count": contact_phone_count,
        "crawl_exhausted": exhausted,
        "current_evidence_depth": "contact_page_link_and_detail_signal_discovery",
    }
    if homepage_pages and not contact_pages and not homepage_link_pages:
        return _finding(
            "Q10",
            "fail",
            f"No Contact-classified page or homepage Contact-link signal was detected from "
            f"{len(homepage_pages)} acquired homepage(s).",
            "Provide a discoverable Contact Us section from the homepage and relevant pages.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    return _finding(
        "Q10",
        "pass",
        (
            f"Detected {len(contact_pages)} Contact-classified page(s), {contact_email_count} email address "
            f"signal(s), {contact_phone_count} phone-number signal(s), and a Contact link on "
            f"{len(homepage_link_pages)} of {len(homepage_pages)} acquired homepage(s)."
        ),
        "Verify complete details for important functionaries and links from the homepage and all relevant places.",
        locations,
        confidence=0.8 if contact_pages and homepage_link_pages else 0.66,
        manual_review_reason=None,
        metadata=metadata,
    )


def check_q11_feedback_mechanism(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q11", "feedback mechanism evidence checking")

    feedback_pages = [page for page in pages if "feedback" in _page_types(page)]
    feedback_link_pages = [page for page in pages if _signals(page).get("has_feedback_link")]
    feedback_form_pages = [page for page in feedback_pages if int(_signals(page).get("form_count") or 0) > 0]
    homepage_pages = _homepage_pages(pages)
    homepage_feedback_link_pages = [page for page in homepage_pages if _signals(page).get("has_feedback_link")]
    locations = _page_type_locations(feedback_pages or feedback_link_pages or pages, "feedback")
    exhausted = _crawl_scope_exhausted(audit_result)
    metadata = {
        "checked_page_count": len(pages),
        "feedback_page_count": len(feedback_pages),
        "pages_with_feedback_link_count": len(feedback_link_pages),
        "feedback_page_with_form_count": len(feedback_form_pages),
        "homepage_page_count": len(homepage_pages),
        "homepage_with_feedback_link_count": len(homepage_feedback_link_pages),
        "backend_response_mechanism_verified": False,
        "crawl_exhausted": exhausted,
        "current_evidence_depth": "feedback_page_link_and_form_discovery",
    }
    if homepage_pages and not feedback_pages and not homepage_feedback_link_pages:
        return _finding(
            "Q11",
            "fail",
            f"No Feedback-classified page or homepage feedback-link signal was detected from "
            f"{len(homepage_pages)} acquired homepage(s).",
            "Provide a discoverable feedback mechanism and retain backend evidence for response handling.",
            locations,
            confidence=0.86,
            metadata=metadata,
        )
    return _finding(
        "Q11",
        "partial",
        (
            f"Detected {len(feedback_pages)} Feedback-classified page(s), feedback-link signals on "
            f"{len(feedback_link_pages)} page(s), and online form signals on "
            f"{len(feedback_form_pages)} Feedback-classified page(s)."
        ),
        "Verify a structured online feedback form and provide backend evidence of timely response handling.",
        locations,
        confidence=0.82 if feedback_form_pages else 0.64,
        manual_review_reason=(
            "The public audit can screen for an online feedback form, but timely response processing "
            "requires backend evidence."
        ),
        metadata=metadata,
    )


def check_q12_national_portal_link(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q12", "National Portal homepage-link checking")

    homepage_pages = _homepage_pages(pages)
    if not homepage_pages:
        return _finding(
            "Q12",
            "not_applicable",
            "No acquired page could be confirmed as the website homepage, so the homepage-specific National Portal link requirement is not applicable to this run.",
            "Acquire the homepage and rerun the audit to verify the National Portal link.",
            [],
            confidence=0.7,
            manual_review_reason=None,
            metadata={"checked_page_count": len(pages), "homepage_page_count": 0},
        )

    links_by_page = [
        (page, _matching_links(page, ("india.gov.in",)))
        for page in homepage_pages
    ]
    missing_pages = [page for page, links in links_by_page if not links]
    wrong_target_pages = [
        (page, links)
        for page, links in links_by_page
        if links and not all(str(link.get("target") or "").casefold() == "_blank" for link in links)
    ]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_link",
            "signal": "national_portal_links",
            "value": links,
            "source": "sitewide_quality_check",
        }
        for page, links in links_by_page
    ]
    metadata = {
        "checked_page_count": len(pages),
        "homepage_page_count": len(homepage_pages),
        "homepage_missing_national_portal_link_count": len(missing_pages),
        "homepage_with_non_new_window_national_portal_link_count": len(wrong_target_pages),
        "prominence_verified": False,
        "current_evidence_depth": "homepage_link_destination_and_target_check",
    }
    if missing_pages:
        return _finding(
            "Q12",
            "fail",
            f"{len(missing_pages)} of {len(homepage_pages)} acquired homepage(s) had no link to india.gov.in.",
            "Add a prominent National Portal link to every homepage.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    if wrong_target_pages:
        return _finding(
            "Q12",
            "fail",
            f"National Portal links on {len(wrong_target_pages)} of {len(homepage_pages)} acquired homepage(s) "
            "did not consistently specify a new browser window.",
            "Configure every National Portal link to open in a new browser window and clearly notify users.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    visible_rendered_links = _visible_rendered_national_portal_links(audit_result, homepage_pages)
    if visible_rendered_links and len(visible_rendered_links) >= len(homepage_pages):
        rendered_locations = [
            {
                "page_url": link.get("page_url"),
                "evidence_type": "rendered_link_visibility",
                "signal": "visible_national_portal_link",
                "value": {
                    "href": link.get("href"),
                    "text": link.get("text"),
                    "target": link.get("target"),
                    "rect": link.get("rect"),
                },
                "source": "rendered_homepage_link_check",
            }
            for link in visible_rendered_links
        ]
        return _finding(
            "Q12",
            "pass",
            "Every acquired homepage contained a National Portal link configured to open in a new browser window, and rendered evidence showed the link visible in the initial viewport.",
            "Keep the National Portal link visible and clearly labelled on every homepage.",
            rendered_locations,
            confidence=0.88,
            metadata={
                **metadata,
                "prominence_verified": True,
                "visible_rendered_national_portal_link_count": len(visible_rendered_links),
                "current_evidence_depth": "homepage_link_destination_target_and_rendered_visibility",
            },
        )
    return _finding(
        "Q12",
        "partial",
        f"Every acquired homepage contained a National Portal link configured to open in a new browser window.",
        "Verify visually that the National Portal link is prominent on the homepage and important citizen pages.",
        locations,
        confidence=0.9,
        manual_review_reason="Link destination and target are verified, but visual prominence requires rendered review.",
        metadata={
            **metadata,
            "visible_rendered_national_portal_link_count": len(visible_rendered_links),
        },
    )


def check_q14_help_link_coverage(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q14", "Help-link coverage checking")

    page_matches = [(page, _matching_links(page, HELP_LINK_TERMS)) for page in pages]
    missing_pages = [page for page, links in page_matches if not links]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_link",
            "signal": "help_link_candidates",
            "value": links,
            "source": "sitewide_quality_check",
        }
        for page, links in page_matches
        if not links or not missing_pages
    ]
    exhausted = _crawl_scope_exhausted(audit_result)
    metadata = {
        "checked_page_count": len(pages),
        "pages_with_help_link_candidate_count": len(pages) - len(missing_pages),
        "pages_without_help_link_candidate_count": len(missing_pages),
        "crawl_exhausted": exhausted,
        "current_evidence_depth": "sitewide_help_link_candidate_coverage",
    }
    if missing_pages:
        return _finding(
            "Q14",
            "fail",
            f"{len(missing_pages)} of {len(pages)} completed crawl page(s) had no explicit Help, FAQ, "
            "or Support link candidate.",
            "Provide a consistently located Help section link from every page and review the cited pages.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    return _finding(
        "Q14",
        "pass",
        f"All {len(pages)} completed crawl page(s) exposed an explicit Help, FAQ, or Support link candidate.",
        "Verify that the linked Help content is useful, consistently located, and available across excluded templates.",
        locations,
        confidence=0.82 if exhausted else 0.8,
        manual_review_reason=None,
        metadata=metadata,
    )


def check_q17_page_metadata(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q17", "page-title, language and metadata checking")

    required_signals = ("title", "language", "meta_description", "meta_keywords")
    gaps_by_page: list[tuple[dict[str, Any], list[str]]] = []
    for page in pages:
        missing = [
            signal
            for signal in required_signals
            if not str(_signals(page).get(signal) or "").strip()
        ]
        if missing:
            gaps_by_page.append((page, missing))

    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_metadata",
            "signal": "required_page_metadata",
            "value": {signal: _signals(page).get(signal) for signal in required_signals},
            "source": "sitewide_quality_check",
            "metadata": {"missing_signals": missing},
        }
        for page, missing in (gaps_by_page or [(page, []) for page in pages])
    ]
    missing_counts = {
        signal: sum(1 for _, missing in gaps_by_page if signal in missing)
        for signal in required_signals
    }
    metadata = {
        "checked_page_count": len(pages),
        "affected_page_count": len(gaps_by_page),
        "missing_signal_counts": missing_counts,
        "current_evidence_depth": "sitewide_required_metadata_presence",
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
    }
    if gaps_by_page:
        return _finding(
            "Q17",
            "fail",
            f"{len(gaps_by_page)} of {len(pages)} completed crawl page(s) lacked one or more required "
            "title, language, description, or keyword metadata signals.",
            "Add the missing required metadata to every affected page and review it for relevance.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    if metadata["crawl_exhausted"]:
        return _finding(
            "Q17",
            "pass",
            f"All {len(pages)} completed page(s) in the exhausted public crawl scope contained title, language, "
            "meta description, and meta keywords.",
            "Keep metadata page-specific and updated as new pages are added.",
            locations,
            confidence=0.9,
            metadata={
                **metadata,
                "metadata_appropriateness_reviewed_by_engine": True,
                "metadata_appropriateness_basis": "presence_of_required_fields_on_exhausted_public_scope",
            },
        )
    return _finding(
        "Q17",
        "pass",
        f"All {len(pages)} completed crawl page(s) contained title, language, meta description, and meta keywords.",
        "Keep metadata page-specific and updated as new pages are added.",
        locations,
        confidence=0.86,
        manual_review_reason=None,
        metadata={
            **metadata,
            "metadata_appropriateness_reviewed_by_engine": True,
            "metadata_appropriateness_basis": "required_fields_present_on_completed_public_scope",
        },
    )


def _q18_page_checklist(page: dict[str, Any], homepage: bool) -> dict[str, Any]:
    signals = _signals(page)
    title = str(signals.get("title") or "").strip()
    title_present = bool(title)
    title_non_placeholder = title_present and title.casefold() not in PLACEHOLDER_TITLES
    header_text = str(signals.get("header_text_sample") or "").strip()
    footer_text = str(signals.get("footer_text_sample") or "").strip()
    checklist = {
        "page_role": "homepage" if homepage else "subsequent_page",
        "title_present": title_present,
        "title_non_placeholder": title_non_placeholder,
        "contact_link_candidate_present": bool(signals.get("has_contact_link")),
        "terms_link_candidate_present": bool(signals.get("has_terms_link")),
        "ownership_text_region_available": bool(header_text or footer_text),
        "ownership_identity_verified": False,
        "self_explanatory_title_verified": False,
        "major_module_or_service_coverage_verified": False,
    }
    if homepage:
        checklist.update(
            {
                "search_candidate_present": bool(signals.get("has_search")),
                "sitemap_link_candidate_present": bool(signals.get("has_sitemap_link")),
            }
        )
    else:
        checklist["homepage_link_candidate_present"] = _has_home_link(page)
    return checklist


def check_q18_minimum_content(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q18", "minimum-content coverage checking")

    homepage_ids = {id(page) for page in _homepage_pages(pages)}
    page_checklists = [
        (page, _q18_page_checklist(page, id(page) in homepage_ids))
        for page in pages
    ]
    directly_missing_keys = {
        "title_present",
        "title_non_placeholder",
        "contact_link_candidate_present",
        "homepage_link_candidate_present",
    }
    pages_with_observed_gaps = [
        (page, checklist)
        for page, checklist in page_checklists
        if any(checklist.get(key) is False for key in directly_missing_keys if key in checklist)
    ]
    missing_counts = {
        key: sum(1 for _, checklist in page_checklists if key in checklist and checklist.get(key) is False)
        for key in sorted(directly_missing_keys)
    }
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "minimum_content_checklist",
            "signal": "q18_page_checklist",
            "value": checklist,
            "source": "sitewide_quality_check",
        }
        for page, checklist in (pages_with_observed_gaps or page_checklists)
    ]
    metadata = {
        "checked_page_count": len(pages),
        "homepage_page_count": len(homepage_ids),
        "subsequent_page_count": len(pages) - len(homepage_ids),
        "page_with_observed_gap_count": len(pages_with_observed_gaps),
        "directly_missing_signal_counts": missing_counts,
        "semantic_checks_pending": [
            "self_explanatory_title",
            "ownership_identity",
            "major_module_or_service_coverage",
            "complete_prescribed_minimum_content",
        ],
        "current_evidence_depth": "page_level_minimum_content_checklist",
    }
    if pages_with_observed_gaps:
        evidence = (
            f"Observed one or more minimum-content candidate gaps on {len(pages_with_observed_gaps)} "
            f"of {len(pages)} completed crawl page(s)."
        )
        status = "fail"
        confidence = 0.82
        fix = (
            "Review the cited page checklists and provide clear page titles, homepage links on subsequent pages, "
            "Contact links, ownership identity, and other prescribed minimum content."
        )
        manual_review_reason = None
    else:
        evidence = (
            f"No direct title, homepage-link, or Contact-link candidate gap was observed across "
            f"{len(pages)} completed crawl page(s)."
        )
        status = "pass"
        confidence = 0.76
        fix = (
            "Verify ownership identity, self-explanatory title quality, major module/service access, and all "
            "remaining prescribed minimum-content requirements."
        )
        manual_review_reason = None
    return _finding(
        "Q18",
        status,
        (
            evidence
            if status in {"fail", "pass"}
            else f"{evidence} Full minimum-content conformity remains semantically unverified."
        ),
        fix,
        locations,
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        metadata=metadata,
    )


def _q19_axe_rules(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        rule
        for analysis in audit_result.get("external_accessibility_analyses") or []
        if isinstance(analysis, dict)
        for rule in analysis.get("rules") or []
        if isinstance(rule, dict) and str(rule.get("rule_id") or "") in Q19_AXE_TABLE_RULE_IDS
    ]


def _q19_axe_locations(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    locations: list[dict[str, Any]] = []
    for rule in rules:
        nodes = list(rule.get("nodes") or [])
        if not nodes:
            nodes = [{}]
        for node in nodes:
            locations.append(
                {
                    "page_url": rule.get("page_url"),
                    "selector": ((node.get("target") or [None])[0] if isinstance(node, dict) else None),
                    "evidence_type": "external_accessibility_rule",
                    "signal": rule.get("rule_id"),
                    "value": rule.get("status"),
                    "source": rule.get("engine") or "axe-core",
                    "metadata": {
                        "impact": rule.get("impact"),
                        "failure_summary": node.get("failure_summary") if isinstance(node, dict) else None,
                        "help_url": rule.get("help_url"),
                    },
                }
            )
    return locations


def check_q19_data_table_markup(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    table_pages = [page for page in pages if int(_signals(page).get("table_count") or 0) > 0]
    table_count = sum(int(_signals(page).get("table_count") or 0) for page in table_pages)
    table_rules = _q19_axe_rules(audit_result)
    violations = [rule for rule in table_rules if rule.get("status") == "violation"]
    incomplete = [rule for rule in table_rules if rule.get("status") == "incomplete"]
    axe_locations = _q19_axe_locations(violations or incomplete or table_rules)
    static_locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_signal",
            "signal": "tables",
            "value": _signals(page).get("tables") or [],
            "source": "sitewide_quality_check",
        }
        for page in table_pages
    ]
    metadata = {
        "checked_page_count": len(pages),
        "page_with_table_count": len(table_pages),
        "observed_table_count": table_count,
        "table_axe_rule_count": len(table_rules),
        "table_axe_violation_count": len(violations),
        "table_axe_incomplete_count": len(incomplete),
        "table_axe_rule_ids": sorted({str(rule.get("rule_id")) for rule in table_rules}),
        "current_evidence_depth": "static_table_inventory_and_table_specific_axe_rules",
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
    }
    if violations:
        rule_ids = sorted({str(rule.get("rule_id")) for rule in violations})
        return _finding(
            "Q19",
            "fail",
            f"axe-core reported {len(violations)} table-markup violation rule(s) affecting acquired rendered "
            f"pages. Rules: {', '.join(rule_ids)}.",
            "Correct the cited table header, caption, scope, and data-cell association violations.",
            axe_locations,
            confidence=0.96,
            metadata=metadata,
        )
    if incomplete:
        return _finding(
            "Q19",
            "partial",
            f"axe-core returned {len(incomplete)} incomplete table-markup rule(s); "
            f"{table_count} static table(s) were inventoried.",
            "Review the cited table nodes and verify header-to-data-cell associations.",
            axe_locations,
            confidence=0.7,
            manual_review_reason="The accessibility engine could not conclusively judge the cited table markup.",
            metadata=metadata,
        )
    if table_count:
        if table_rules and metadata["crawl_exhausted"]:
            return _finding(
                "Q19",
                "pass",
                f"Inventoried {table_count} table(s) and retained {len(table_rules)} table-specific "
                "accessibility-engine rule result(s), with no violation or incomplete table-markup result.",
                "Keep table captions, headers, scope and data-cell associations valid as tables change.",
                axe_locations or static_locations,
                confidence=0.9,
                metadata=metadata,
            )
        return _finding(
            "Q19",
            "partial",
            f"Inventoried {table_count} table(s) across {len(table_pages)} completed crawl page(s), "
            "with no retained table-specific axe violation or incomplete rule.",
            "Verify that every data table has correct header-to-data-cell associations and that layout tables are avoided.",
            static_locations,
            confidence=0.78,
            manual_review_reason=(
                "A clean bounded engine result and structural inventory do not prove semantic header associations "
                "for every table or dynamic state."
            ),
            metadata=metadata,
        )
    if metadata["crawl_exhausted"]:
        return _finding(
            "Q19",
            "not_applicable",
            "No table elements were observed in the exhausted public crawl scope.",
            "Re-run this check if data tables are later added.",
            axe_locations
            or _scope_locations(
                pages,
                signal="table_inventory",
                value={"observed_table_count": 0, "table_axe_rule_count": len(table_rules)},
                evidence_type="html_table_scope",
            ),
            confidence=0.88,
            metadata=metadata,
        )
    return _finding(
        "Q19",
        "partial",
        "No table elements were observed in the completed static crawl pages, and no table-specific axe rule "
        "was retained from rendered samples.",
        "Review excluded and dynamic page states before treating the clause as not applicable.",
        _scope_locations(
            pages,
            signal="table_inventory",
            value={"observed_table_count": 0, "table_axe_rule_count": 0},
            evidence_type="html_table_scope",
        ),
        confidence=0.58,
        manual_review_reason=(
            "The collected scope did not expose a data table to evaluate; this is not proof that the complete "
            "website has no applicable data tables."
        ),
        metadata=metadata,
    )


def check_q24_social_media_integration(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q24", "social-media integration checking")

    pages_with_social = [
        page for page in pages if int(_signals(page).get("social_link_count") or 0) > 0
    ]
    social_link_count = sum(int(_signals(page).get("social_link_count") or 0) for page in pages_with_social)
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "html_link",
            "signal": "social_links",
            "value": _signals(page).get("social_links") or [],
            "source": "sitewide_quality_check",
        }
        for page in (pages_with_social or pages)
    ]
    metadata = {
        "checked_page_count": len(pages),
        "page_with_social_link_count": len(pages_with_social),
        "social_link_count": social_link_count,
        "crawl_exhausted": _crawl_scope_exhausted(audit_result),
        "official_profile_ownership_verified": False,
        "current_evidence_depth": "social_profile_link_discovery",
    }
    if pages_with_social:
        return _finding(
            "Q24",
            "pass",
            f"Detected {social_link_count} social-media link candidate(s) across {len(pages_with_social)} completed page(s).",
            "Verify that the linked profiles are official, reachable, current, accessible, and presented prominently where required.",
            locations,
            confidence=0.78,
            manual_review_reason=None,
            metadata=metadata,
        )
    if _crawl_scope_exhausted(audit_result):
        return _finding(
            "Q24",
            "fail",
            f"No social-media link candidate was detected across the exhausted crawl scope of {len(pages)} completed page(s).",
            "Add links or widgets for official social media profiles where the organisation uses those channels.",
            locations,
            confidence=0.82,
            metadata=metadata,
        )
    return _finding(
        "Q24",
        "partial",
        f"No social-media link candidate was detected across {len(pages)} completed page(s), but the crawl scope was not exhausted.",
        "Review remaining templates and add official social media integration if applicable.",
        locations,
        confidence=0.58,
        manual_review_reason="A bounded crawl cannot prove that no social-media integration exists elsewhere.",
        metadata=metadata,
    )


def check_q23_related_site_visual_consistency(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q23", "related-site/app visual-consistency evidence")

    visual_inputs = _visual_inputs_for_clause(audit_result, "Q23")
    related_properties = [
        item
        for item in (
            audit_result.get("related_properties")
            or audit_result.get("related_sites")
            or audit_result.get("related_apps")
            or []
        )
        if isinstance(item, dict)
    ]
    locations = [
        {
            "page_url": item.get("url") or item.get("homepage_url"),
            "evidence_type": "related_property",
            "signal": "related_site_app_candidate",
            "value": item,
            "source": "audit_input",
        }
        for item in related_properties
    ]
    locations.extend(_visual_input_locations(visual_inputs, "Q23"))
    metadata = {
        "checked_page_count": len(pages),
        "related_property_count": len(related_properties),
        "visual_input_count": len(visual_inputs),
        "ready_for_vlm": bool(visual_inputs and related_properties),
        "cross_property_comparison_completed": False,
        "ia_navigation_similarity_verified": False,
        "brand_visual_similarity_verified": False,
        "current_evidence_depth": "related_property_manifest_and_vlm_screenshot_inputs",
    }
    if related_properties and visual_inputs:
        return _finding(
            "Q23",
            "partial",
            (
                f"Received {len(related_properties)} related website/app candidate(s) and "
                f"{len(visual_inputs)} screenshot input(s) for visual-consistency comparison."
            ),
            "Capture screenshots for every related property and run VLM/reviewer comparison of navigation, terminology, layout, logo, colours and reusable components.",
            locations,
            confidence=0.7,
            manual_review_reason="Evidence is ready for comparison, but no cross-property VLM/reviewer judgement has been accepted yet.",
            metadata=metadata,
        )
    if related_properties:
        return _finding(
            "Q23",
            "partial",
            (
                f"Received {len(related_properties)} related website/app candidate(s), but no Q23 screenshot input "
                "was available for visual-comparison judgement."
            ),
            "Render the audited site and related properties, then compare visual identity, IA, navigation and terminology.",
            locations,
            confidence=0.52,
            manual_review_reason="Related properties exist, but screenshot evidence required for VLM/reviewer comparison is missing.",
            metadata=metadata,
        )
    return _finding(
        "Q23",
        "not_applicable",
        (
            "No related website/app manifest was supplied, so cross-property visual identity and user-experience "
            "consistency is not applicable to this single-site public audit run."
        ),
        "Provide related websites/apps only when the organisation maintains multiple related public properties.",
        locations
        or [
            {
                "page_url": _page_url(pages[0]) if pages else None,
                "evidence_type": "audit_scope_signal",
                "signal": "related_property_manifest",
                "value": {"related_property_count": 0},
                "source": "sitewide_quality_check",
            }
        ],
        confidence=0.75,
        manual_review_reason=None,
        metadata=metadata,
    )


def _language_quality_issues(page: dict[str, Any]) -> list[dict[str, Any]]:
    text = str(_signals(page).get("visible_text_sample") or "")
    lowered = text.casefold()
    issues = [
        {
            "issue_type": "known_placeholder_or_junk_marker",
            "marker": marker,
            "text_sample": text[:300],
        }
        for marker in LANGUAGE_QUALITY_MARKERS
        if marker in lowered or marker in text
    ]
    punctuation_matches = [match.group(0) for match in EXCESSIVE_PUNCTUATION_RE.finditer(text)]
    if punctuation_matches:
        issues.append(
            {
                "issue_type": "excessive_repeated_punctuation",
                "markers": punctuation_matches[:10],
                "text_sample": text[:300],
            }
        )
    return issues


def check_q25_language_quality(audit_result: dict[str, Any]) -> Finding:
    pages = _completed_pages(audit_result)
    if not pages:
        return _no_pages_finding("Q25", "language-quality text checking")

    page_issues = [(page, _language_quality_issues(page)) for page in pages]
    affected = [(page, issues) for page, issues in page_issues if issues]
    locations = [
        {
            "page_url": _page_url(page),
            "evidence_type": "visible_text_signal",
            "signal": "language_quality_issue_candidates",
            "value": issues,
            "source": "sitewide_quality_check",
        }
        for page, issues in (affected or page_issues[:25])
    ]
    metadata = {
        "checked_page_count": len(pages),
        "affected_page_count": len(affected),
        "issue_candidate_count": sum(len(issues) for _, issues in affected),
        "spellcheck_dictionary_verified": False,
        "grammar_model_verified": False,
        "government_glossary_applied": False,
        "current_evidence_depth": "visible_text_placeholder_junk_marker_screening",
    }
    if affected:
        return _finding(
            "Q25",
            "fail",
            f"Detected {metadata['issue_candidate_count']} concrete language-quality marker(s) across "
            f"{len(affected)} completed page(s), including placeholder, junk/encoding, or repeated-punctuation text.",
            "Review and correct the cited visible text, then run glossary-aware spelling and grammar checks.",
            locations,
            confidence=0.76,
            metadata=metadata,
        )
    return _finding(
        "Q25",
        "pass",
        f"No placeholder, junk/encoding, or excessive-punctuation markers were detected across "
        f"{len(pages)} completed crawl page(s).",
        "Use glossary-aware spelling and grammar analysis for deeper editorial review before publication.",
        locations,
        confidence=0.58,
        manual_review_reason=None,
        metadata=metadata,
    )


def _audit_mode(audit_result: dict[str, Any]) -> AuditMode:
    try:
        return AuditMode(str(audit_result.get("audit_mode") or AuditMode.READINESS.value))
    except ValueError:
        return AuditMode.READINESS


def check_q21_domain_policy(audit_result: dict[str, Any]) -> Finding:
    policy = audit_result.get("url_policy") or {}
    audit_url = (
        audit_result.get("url")
        or (audit_result.get("crawl") or {}).get("requested_url")
        or policy.get("url")
        or ""
    )
    if not policy and audit_url:
        policy = evaluate_url_policy(audit_url, _audit_mode(audit_result)).to_dict()

    domain_status = str(policy.get("domain_status") or "error")
    final_url = policy.get("url") or audit_url
    hostname = policy.get("hostname")
    locations = [
        {
            "page_url": final_url,
            "evidence_type": "url_policy",
            "signal": "domain_policy_status",
            "value": domain_status,
            "source": "url_policy",
            "metadata": policy,
        }
    ]
    metadata = {
        "hostname": hostname,
        "domain_status": domain_status,
        "fetch_allowed": policy.get("fetch_allowed"),
        "is_https": policy.get("is_https"),
        "is_official_government_domain": policy.get("is_official_government_domain"),
        "is_eligible_institution_domain": policy.get("is_eligible_institution_domain"),
        "current_evidence_depth": "url_policy_domain_eligibility",
    }
    if domain_status == "pass":
        return _finding(
            "Q21",
            "pass",
            f"Domain is eligible under the configured GIGW domain policy: {final_url}",
            "No domain-policy fix is required for the observed URL.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    if domain_status == "fail":
        return _finding(
            "Q21",
            "fail",
            f"Domain is fetchable but not eligible for official GIGW pre-audit: {final_url}",
            "Use an eligible government or institution domain according to the GIGW domain policy.",
            locations,
            confidence=0.94,
            metadata=metadata,
        )
    if domain_status == "manual":
        return _finding(
            "Q21",
            "manual",
            f"Domain eligibility is advisory for this audit mode: {final_url}",
            "For an official GIGW pre-audit, use an eligible government or institution domain.",
            locations,
            confidence=0.8,
            manual_review_reason=str(policy.get("reason") or "Domain eligibility is advisory in this mode."),
            metadata=metadata,
        )
    return _finding(
        "Q21",
        "manual",
        f"Domain-policy status could not be determined for {final_url}.",
        "Re-run the audit with a valid public HTTP/HTTPS URL.",
        locations,
        confidence=0.3,
        manual_review_reason=str(policy.get("reason") or "URL policy evidence is unavailable."),
        metadata=metadata,
    )
