from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime
from typing import Any
from urllib.parse import urljoin, urlsplit

from app.core.enums import AuditMode
from app.crawler.url_policy import evaluate_url_policy
from app.engine.contracts import AuditExecutionPlan, ClauseExecutionPlan, ExecutionDisposition
from app.evidence.completeness import assess_evidence_completeness
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


Q08_TIME_SENSITIVE_PAGE_TYPES = {
    "announcement",
    "news",
    "press_release",
    "recruitment",
    "tender",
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
ACCESSIBILITY_ENGINE_DIRECT_PASS_CLAUSES = {
    "A07",
    "A08",
    "A11",
    "A14",
    "A18",
    "A36",
}
ACCESSIBILITY_ENGINE_FAILURE_ONLY_CLAUSES = ACCESSIBILITY_ENGINE_DIRECT_PASS_CLAUSES
BROWSER_FAILURE_ONLY_CLAUSES = {
    "Q13",
    "Q15",
    "Q16",
    "Q20",
    "A02",
    "A03",
    "A04",
    "A05",
    "A06",
    "A13",
    "A15",
    "A17",
    "A19",
    "A20",
    "A21",
    "A22",
    "A24",
    "A25",
    "A26",
    "A32",
    "A34",
    "A35",
    "A37",
    "A39",
    "A40",
    "A41",
    "A50",
}
PUBLIC_SCOPE_PASS_CLAUSES = {
    "Q01",
    "Q02",
    "Q03",
    "Q09",
    "Q10",
    "Q14",
    "Q18",
    "Q24",
    "Q23",
    "A01",
    "A09",
    "A12",
    "A16",
    "A30",
    "A42",
    "A43",
    "A46",
    "L01",
    "L04",
    "L06",
    "L08",
    "L09",
    "L10",
}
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


def _disposition(
    implementation_status: str,
    evidence_allows_execution: bool,
    missing_channels: list[str],
) -> ExecutionDisposition:
    if implementation_status == "backend_required":
        return ExecutionDisposition.BACKEND_EVIDENCE_REQUIRED
    if implementation_status not in {"implemented", "partially_implemented"}:
        return ExecutionDisposition.BLOCKED_CHECKER_NOT_IMPLEMENTED
    if not evidence_allows_execution:
        return ExecutionDisposition.BLOCKED_MISSING_EVIDENCE
    if implementation_status == "partially_implemented":
        return ExecutionDisposition.LIMITED_CHECKER_COVERAGE
    if missing_channels:
        return ExecutionDisposition.LIMITED_EVIDENCE
    return ExecutionDisposition.READY_FOR_CURRENT_CHECKER


def _clause_evidence_ids(evidence_graph: dict[str, Any]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for link in evidence_graph.get("clause_evidence_links") or []:
        if not isinstance(link, dict) or not link.get("clause_id"):
            continue
        clause_id = str(link.get("clause_id"))
        grouped.setdefault(clause_id, [])
        grouped[clause_id].extend(str(evidence_id) for evidence_id in link.get("evidence_ids") or [])
    return {
        clause_id: list(dict.fromkeys(evidence_ids))
        for clause_id, evidence_ids in grouped.items()
    }


def _l07_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    link_check = audit_result.get("link_check") or {}
    summary = link_check.get("summary") or {}
    crawl = audit_result.get("crawl") or {}
    rendered_second_pass = ((audit_result.get("rendered_link_discovery") or {}).get("second_pass") or {})
    broken_count = int(summary.get("broken_count") or 0)
    unverified_count = int(summary.get("unverified_count") or 0)
    remaining_count = int(summary.get("remaining_count") or 0)
    checked_count = int(summary.get("checked_count") or summary.get("checked_link_count") or 0)
    scope_truncated = bool(summary.get("limit_reached")) or int(summary.get("truncated_count") or 0) > 0
    supplemental_scope_exhausted = (
        not rendered_second_pass
        or (
            rendered_second_pass.get("status") == "completed"
            and int(rendered_second_pass.get("remaining_target_count") or 0) == 0
        )
    )
    crawl_exhausted = (
        crawl.get("status") == "completed"
        and crawl.get("stop_reason") == "queue_exhausted"
        and int(crawl.get("frontier_url_count") or 0) == 0
        and supplemental_scope_exhausted
    )
    if broken_count:
        return ["fail"]
    if (
        link_check.get("status") == "completed"
        and checked_count > 0
        and unverified_count == 0
        and remaining_count == 0
        and not scope_truncated
        and crawl_exhausted
    ):
        return ["pass", "fail"]
    return []


def _document_records(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for page in _completed_pages(audit_result):
        signals = page.get("signals") or {}
        for field_name in ("file_links", "document_links"):
            for document in signals.get(field_name) or []:
                if isinstance(document, dict):
                    records.append(document)
    for document in (audit_result.get("site_signals") or {}).get("document_inventory") or []:
        if isinstance(document, dict):
            records.append(document)
    return records


def _q06_document_metadata_complete(document: dict[str, Any]) -> bool:
    label = " ".join(
        str(document.get(key) or "")
        for key in ("text", "link_text", "title", "aria_label")
    ).strip()
    extension = str(document.get("extension") or document.get("document_type") or "").strip()
    format_hint = str(document.get("format_hint") or "").strip()
    return bool(
        label
        and (extension or format_hint)
        and str(document.get("size_text") or "").strip()
        and document.get("usage_instruction_present")
    )


def _q06_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    documents = _document_records(audit_result)
    incomplete_count = sum(1 for document in documents if not _q06_document_metadata_complete(document))
    if incomplete_count:
        return ["fail"]
    if not _crawl_scope_exhausted(audit_result):
        return []
    if documents:
        return ["pass"]
    return ["not_applicable"]


def _q03_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    documents = _document_records(audit_result)
    if not documents and _crawl_scope_exhausted(audit_result):
        return ["not_applicable"]
    return []


def _q07_candidate_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for page in _completed_pages(audit_result):
        signals = page.get("signals") or {}
        text = _page_text(page).casefold()
        if (
            _page_types(page) & Q07_REQUIRED_PAGE_TYPES
            or signals.get("file_links")
            or signals.get("forms")
            or any(
                term in text
                for term in ("circular", "notification", "recruitment", "scheme", "service", "application form")
            )
        ):
            candidates.append(page)
    return candidates


def _q07_page_has_direct_attribute_gap(page: dict[str, Any]) -> bool:
    signals = page.get("signals") or {}
    text = _page_text(page).casefold()
    title = str(signals.get("title") or "").strip()
    if not title or title.casefold() in PLACEHOLDER_TITLES:
        return True
    page_types = _page_types(page)
    non_english = bool(signals.get("hindi_content_present")) or str(signals.get("language") or "").casefold().startswith("hi")
    if non_english and not str(signals.get("language") or "").strip():
        return True
    has_purpose_or_procedure = (
        any(term in text for term in Q07_PROCEDURE_TERMS)
        or bool(signals.get("forms"))
        or bool(signals.get("file_links"))
    )
    if not has_purpose_or_procedure:
        return True
    requires_validity = bool(
        page_types & {"circular", "notification", "recruitment", "tender"}
        or any(term in text for term in ("notice", "recruitment", "tender", "validity", "last date", "closing date"))
    )
    if requires_validity and not any(term in text for term in Q07_VALIDITY_TERMS):
        return True
    return False


def _q07_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    candidate_pages = _q07_candidate_pages(audit_result)
    if any(_q07_page_has_direct_attribute_gap(page) for page in candidate_pages):
        return ["fail"]
    if not _crawl_scope_exhausted(audit_result):
        return []
    if candidate_pages:
        return ["pass"]
    return ["not_applicable"]


def _page_types(page: dict[str, Any]) -> set[str]:
    classification = (page.get("signals") or {}).get("page_classification") or {}
    return {str(page_type) for page_type in classification.get("page_types") or []}


def _page_text(page: dict[str, Any]) -> str:
    signals = page.get("signals") or {}
    return " ".join(
        str(signals.get(key) or "")
        for key in (
            "title",
            "visible_text_sample",
            "body_text_sample",
            "main_text_sample",
            "header_text_sample",
            "footer_text_sample",
        )
    )


def _is_homepage_url(url: str) -> bool:
    return (urlsplit(url).path or "/").strip("/") == ""


def _normalize_url(value: str | None, base_url: str | None = None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if base_url:
        raw = urljoin(base_url, raw)
    return raw.split("#", 1)[0].strip()


def _has_home_link(page: dict[str, Any]) -> bool:
    for link in (page.get("signals") or {}).get("links") or []:
        if not isinstance(link, dict):
            continue
        href = str(link.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        path = urlsplit(href).path or "/"
        text = str(link.get("text") or link.get("aria_label") or link.get("title") or "").casefold()
        if path.rstrip("/") == "" or "home" in text:
            return True
    return False


def _link_text(link: dict[str, Any]) -> str:
    return " ".join(
        str(link.get(key) or "")
        for key in ("text", "title", "aria_label", "href", "context")
    ).casefold()


def _has_link_matching_terms(page: dict[str, Any], terms: tuple[str, ...]) -> bool:
    return any(
        any(term in _link_text(link) for term in terms)
        for link in (page.get("signals") or {}).get("links") or []
        if isinstance(link, dict)
    )


def _q08_candidate_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        page
        for page in _completed_pages(audit_result)
        if _page_types(page) & Q08_TIME_SENSITIVE_PAGE_TYPES
    ]


def _q08_reference_date(audit_result: dict[str, Any]) -> date:
    raw = str(audit_result.get("audit_date") or audit_result.get("started_at") or "")
    if raw:
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            pass
    return date.today()


def _q08_expiry_dates(page: dict[str, Any]) -> list[date]:
    dates: list[date] = []
    signals = page.get("signals") or {}
    for record in signals.get("expiry_dates") or signals.get("validity_dates") or []:
        if isinstance(record, dict) and record.get("normalized_date"):
            try:
                dates.append(date.fromisoformat(str(record["normalized_date"])[:10]))
            except ValueError:
                pass
    for match in Q08_DATE_LABEL_RE.finditer(_page_text(page)):
        raw_date = re.sub(r"(\d)(st|nd|rd|th)", r"\1", match.group("date"), flags=re.IGNORECASE)
        for fmt in Q08_DATE_FORMATS:
            try:
                dates.append(datetime.strptime(raw_date, fmt).date())
                break
            except ValueError:
                continue
    return dates


def _q08_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    candidate_pages = _q08_candidate_pages(audit_result)
    exhausted = _crawl_scope_exhausted(audit_result)
    if not candidate_pages:
        return ["not_applicable"] if exhausted else []
    reference_date = _q08_reference_date(audit_result)
    missing_expiry = False
    for page in candidate_pages:
        expiry_dates = _q08_expiry_dates(page)
        if not expiry_dates:
            missing_expiry = True
            continue
        text = _page_text(page).casefold()
        archived = any(term in text for term in Q08_ARCHIVE_TERMS) or "archive" in _page_types(page)
        if any(expiry_date < reference_date for expiry_date in expiry_dates) and not archived:
            return ["fail"]
    if missing_expiry:
        return []
    return ["pass"] if exhausted else []


def _q05_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    homepage_pages = _homepage_pages(_completed_pages(audit_result))
    if not homepage_pages:
        return []
    dated_pages = [
        page
        for page in homepage_pages
        if (page.get("signals") or {}).get("last_updated_dates")
    ]
    if len(dated_pages) == len(homepage_pages):
        return ["pass"]
    return []


def _q01_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    homepage_pages = _homepage_pages(_completed_pages(audit_result))
    if not homepage_pages:
        return []
    for page in homepage_pages:
        signals = page.get("signals") or {}
        has_identity = bool(signals.get("has_national_emblem"))
        if not has_identity:
            for image in signals.get("all_images") or []:
                if not isinstance(image, dict):
                    continue
                image_text = " ".join(
                    str(image.get(key) or "")
                    for key in ("src", "alt", "title", "aria_label", "class", "id")
                ).casefold()
                if any(term in image_text for term in ("emblem", "logo", "ashoka", "satyamev", "government", "ministry", "department")):
                    has_identity = True
                    break
        if not has_identity:
            return []
    return ["pass"]


def _q02_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    identity_terms = (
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
    pages_with_identity = 0
    for page in pages:
        signals = page.get("signals") or {}
        text = " ".join(
            str(signals.get(key) or "")
            for key in ("header_text_sample", "footer_text_sample", "title", "visible_text_sample")
        ).casefold()
        if any(term in text for term in identity_terms):
            pages_with_identity += 1
    if pages_with_identity == len(pages):
        return ["pass"]
    if _crawl_scope_exhausted(audit_result) and pages_with_identity == 0:
        return ["fail"]
    return []


def _q23_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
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
    if not related_properties:
        return ["not_applicable"]
    return []


def _homepage_pages(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    classified = [page for page in pages if "homepage" in _page_types(page)]
    if classified:
        return classified
    return [
        page
        for page in pages
        if (urlsplit(str(page.get("final_url") or page.get("requested_url") or "")).path or "/").strip("/") == ""
    ]


def _q12_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    homepage_pages = _homepage_pages(_completed_pages(audit_result))
    if not homepage_pages:
        return []
    for page in homepage_pages:
        links = [
            link
            for link in (page.get("signals") or {}).get("links") or []
            if isinstance(link, dict) and "india.gov.in" in str(link.get("href") or "").casefold()
        ]
        if not links:
            return ["fail"]
        if any(str(link.get("target") or "").casefold() != "_blank" for link in links):
            return ["fail"]
    rendered_by_url: dict[str, dict[str, Any]] = {}
    for rendered in audit_result.get("rendered_pages") or []:
        if not isinstance(rendered, dict) or rendered.get("status") != "completed":
            continue
        for key in ("final_url", "requested_url"):
            normalized = _normalize_url(str(rendered.get(key) or ""))
            if normalized:
                rendered_by_url[normalized] = rendered
    visible_homepage_count = 0
    for page in homepage_pages:
        rendered = rendered_by_url.get(_normalize_url(str(page.get("final_url") or page.get("requested_url") or "")))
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
                visible_homepage_count += 1
                break
    if visible_homepage_count >= len(homepage_pages):
        return ["pass"]
    return []


def _q21_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    policy = audit_result.get("url_policy") or {}
    audit_url = (
        audit_result.get("url")
        or (audit_result.get("crawl") or {}).get("requested_url")
        or policy.get("url")
        or ""
    )
    if not policy and audit_url:
        try:
            audit_mode = AuditMode(str(audit_result.get("audit_mode") or AuditMode.READINESS.value))
        except ValueError:
            audit_mode = AuditMode.READINESS
        policy = evaluate_url_policy(str(audit_url), audit_mode).to_dict()
    domain_status = str(policy.get("domain_status") or "")
    if domain_status == "pass":
        return ["pass"]
    if domain_status == "fail":
        return ["fail"]
    return []


def _q09_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    homepage_pages = _homepage_pages(pages)
    if (
        homepage_pages
        and not any("about" in _page_types(page) for page in pages)
        and not any((page.get("signals") or {}).get("has_about_link") for page in homepage_pages)
    ):
        return ["fail"]
    if not _crawl_scope_exhausted(audit_result):
        return []
    if any("about" in _page_types(page) or (page.get("signals") or {}).get("has_about_link") for page in pages):
        return ["pass"]
    return ["fail"]


def _q10_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    homepage_pages = _homepage_pages(pages)
    has_contact = any("contact" in _page_types(page) for page in pages)
    has_homepage_contact_link = any((page.get("signals") or {}).get("has_contact_link") for page in homepage_pages)
    if homepage_pages and not has_contact and not has_homepage_contact_link:
        return ["fail"]
    if not _crawl_scope_exhausted(audit_result):
        return []
    if has_contact or has_homepage_contact_link:
        return ["pass"]
    return ["fail"]


def _q11_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    homepage_pages = _homepage_pages(pages)
    if (
        homepage_pages
        and not any("feedback" in _page_types(page) for page in pages)
        and not any((page.get("signals") or {}).get("has_feedback_link") for page in homepage_pages)
    ):
        return ["fail"]
    if not _crawl_scope_exhausted(audit_result):
        return []
    if any("feedback" in _page_types(page) or (page.get("signals") or {}).get("has_feedback_link") for page in pages):
        return []
    return ["fail"]


def _q14_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    missing_pages = [
        page
        for page in pages
        if not _has_link_matching_terms(page, ("help", "faq", "frequently asked", "support"))
    ]
    return ["fail"] if missing_pages else ["pass"]


def _q17_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    required_signals = ("title", "language", "meta_description", "meta_keywords")
    pages = _completed_pages(audit_result)
    for page in pages:
        signals = page.get("signals") or {}
        if any(not str(signals.get(signal) or "").strip() for signal in required_signals):
            return ["fail"]
    if pages and _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _q18_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    for page in pages:
        signals = page.get("signals") or {}
        title = str(signals.get("title") or "").strip()
        if not title or title.casefold() in PLACEHOLDER_TITLES:
            return ["fail"]
        if not signals.get("has_contact_link"):
            return ["fail"]
        page_types = _page_types(page)
        is_homepage = "homepage" in page_types or _is_homepage_url(
            str(page.get("final_url") or page.get("requested_url") or "")
        )
        if not is_homepage and not _has_home_link(page):
            return ["fail"]
    return ["pass"]


def _q24_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages or not _crawl_scope_exhausted(audit_result):
        return []
    social_link_count = sum(
        int((page.get("signals") or {}).get("social_link_count") or 0)
        for page in pages
    )
    return ["fail"] if social_link_count == 0 else ["pass"]


def _q25_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    for page in pages:
        text = _page_text(page).casefold()
        if any(marker in text for marker in LANGUAGE_QUALITY_MARKERS):
            return ["fail"]
        if EXCESSIVE_PUNCTUATION_RE.search(text):
            return ["fail"]
    return ["pass"]


def _a01_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    missing_alt_count = sum(
        int((page.get("signals") or {}).get("images_missing_alt") or 0)
        for page in pages
    )
    if missing_alt_count:
        return ["fail"]
    image_count = sum(int((page.get("signals") or {}).get("image_count") or 0) for page in pages)
    if image_count:
        return ["pass"]
    return []


def _public_text_screen_allowed_statuses(audit_result: dict[str, Any]) -> list[str]:
    return ["fail", "pass"] if _completed_pages(audit_result) else []


def _a13_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    saw_autoplay_audio = False
    for page in _completed_pages(audit_result):
        for media in (page.get("signals") or {}).get("media_elements") or []:
            if not isinstance(media, dict):
                continue
            if (
                media.get("tag") == "audio"
                and media.get("autoplay")
            ):
                saw_autoplay_audio = True
                if not media.get("controls") and not media.get("muted"):
                    return ["fail"]
    if not saw_autoplay_audio and _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _accessibility_engine_allowed_final_statuses(
    audit_result: dict[str, Any],
    clause_id: str,
) -> list[str]:
    saw_pass = False
    for analysis in audit_result.get("external_accessibility_analyses") or []:
        if not isinstance(analysis, dict):
            continue
        for rule in analysis.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            if clause_id in {str(item) for item in rule.get("related_gigw_clauses") or []}:
                if rule.get("status") == "violation":
                    return ["fail"]
                if rule.get("status") == "incomplete":
                    return []
                if rule.get("status") == "pass":
                    saw_pass = True
    if saw_pass and clause_id in ACCESSIBILITY_ENGINE_DIRECT_PASS_CLAUSES:
        return ["pass"]
    return []


def _accessibility_analysis_checks_for_clause(
    audit_result: dict[str, Any],
    clause_id: str,
) -> list[dict[str, Any]]:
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


def _browser_observations(audit_result: dict[str, Any], category: str) -> list[dict[str, Any]]:
    return [
        observation
        for observation in (audit_result.get("browser_evidence") or {}).get("observations") or []
        if isinstance(observation, dict) and observation.get("category") == category
    ]


def _browser_summary(audit_result: dict[str, Any]) -> dict[str, Any]:
    summary = (audit_result.get("browser_evidence") or {}).get("summary") or {}
    return summary if isinstance(summary, dict) else {}


def _complete_rendered_public_scope(audit_result: dict[str, Any]) -> bool:
    summary = _browser_summary(audit_result)
    return bool(
        summary.get("crawl_scope_exhausted")
        and summary.get("all_completed_crawl_pages_rendered")
    )


def _has_narrow_reflow_viewport(audit_result: dict[str, Any]) -> bool:
    for observation in _browser_observations(audit_result, "responsive_layout"):
        for snapshot in (observation.get("signals") or {}).get("responsive_snapshots") or []:
            if not isinstance(snapshot, dict):
                continue
            viewport = snapshot.get("viewport") or {}
            try:
                if int(viewport.get("width") or 0) <= 320:
                    return True
            except (TypeError, ValueError):
                continue
    return False


def _complete_cross_engine_comparison_scope(audit_result: dict[str, Any]) -> bool:
    summary = _browser_summary(audit_result)
    try:
        completed_crawl_page_count = int(summary.get("completed_crawl_page_count") or 0)
    except (TypeError, ValueError):
        completed_crawl_page_count = 0
    if not _complete_rendered_public_scope(audit_result) or completed_crawl_page_count <= 0:
        return False

    engine_observations = _browser_observations(audit_result, "browser_engine_coverage")
    attempted_engines = {
        str((observation.get("signals") or {}).get("browser_engine") or "unknown")
        for observation in engine_observations
    }
    completed_engines = {
        str((observation.get("signals") or {}).get("browser_engine") or "unknown")
        for observation in engine_observations
        if observation.get("status") == "evidence_collected"
    }
    known_completed = completed_engines - {"unknown"}
    if len(known_completed) < 2 or (attempted_engines - completed_engines):
        return False

    compared = [
        observation
        for observation in _browser_observations(audit_result, "cross_engine_comparison")
        if len((observation.get("signals") or {}).get("completed_engines") or []) >= 2
    ]
    return len(compared) >= completed_crawl_page_count


def _browser_media_items(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for observation in _browser_observations(audit_result, "rendered_media"):
        for item in (observation.get("signals") or {}).get("media") or []:
            if isinstance(item, dict):
                items.append(item)
    return items


def _has_browser_caption_track(item: dict[str, Any]) -> bool:
    return any(
        str(track.get("kind") or "").lower() in {"captions", "subtitles"}
        for track in item.get("tracks") or []
        if isinstance(track, dict)
    )


def _has_browser_description_or_transcript(item: dict[str, Any]) -> bool:
    has_description = any(
        str(track.get("kind") or "").lower() in {"descriptions", "description"}
        for track in item.get("tracks") or []
        if isinstance(track, dict)
    )
    return has_description or bool(item.get("has_transcript_link_nearby"))


def _browser_failure_allowed_final_statuses(audit_result: dict[str, Any], clause_id: str) -> list[str]:
    if clause_id == "Q13":
        for observation in _browser_observations(audit_result, "cross_engine_comparison"):
            signals = observation.get("signals") or {}
            if (
                observation.get("status") == "potential_gap_observed"
                and len(signals.get("completed_engines") or []) >= 2
                and int(signals.get("difference_count") or 0) > 0
            ):
                return ["fail"]
        regional_gap_count = sum(
            int((observation.get("signals") or {}).get("potential_gap_sample_count") or 0)
            for observation in _browser_observations(audit_result, "regional_text_rendering")
        )
        if _complete_cross_engine_comparison_scope(audit_result) and regional_gap_count == 0:
            return ["pass"]
        return []
    if clause_id == "Q15":
        if any((observation.get("signals") or {}).get("overflow_viewports") for observation in _browser_observations(audit_result, "responsive_layout")):
            return ["fail"]
        if _browser_observations(audit_result, "responsive_layout") and _complete_rendered_public_scope(audit_result):
            return ["pass"]
        return []
    if clause_id == "Q16":
        observations = _browser_observations(audit_result, "browser_scenario:css_disabled")
        for observation in _browser_observations(audit_result, "browser_scenario:css_disabled"):
            layout = (observation.get("signals") or {}).get("layout") or {}
            if int(layout.get("visible_text_length") or 0) == 0:
                return ["fail"]
        return ["pass"] if observations else []
    if clause_id in {"A02", "A03", "A04", "A05", "A06"}:
        observations = _browser_observations(audit_result, "rendered_media")
        media = _browser_media_items(audit_result)
        if observations and not media:
            return ["not_applicable"]
        videos = [item for item in media if item.get("tag") == "video"]
        if clause_id == "A02" and any(not item.get("has_transcript_link_nearby") for item in media):
            return ["fail"]
        if clause_id == "A03" and any(not _has_browser_caption_track(item) for item in videos):
            return ["fail"]
        if clause_id in {"A04", "A06"} and any(
            not _has_browser_description_or_transcript(item) for item in videos
        ):
            return ["fail"]
        if clause_id == "A05":
            live_videos = [
                item
                for item in videos
                if any(term in str(item.get("context") or "").casefold() for term in ("live", "stream", "webcast"))
            ]
            if any(not _has_browser_caption_track(item) for item in live_videos):
                return ["fail"]
        return []
    if clause_id == "A13":
        observations = _browser_observations(audit_result, "rendered_media")
        if any(
            int((observation.get("signals") or {}).get("audible_autoplay_without_controls_count") or 0) > 0
            for observation in observations
        ):
            return ["fail"]
        statuses = _a13_allowed_final_statuses(audit_result)
        if observations and "pass" not in statuses:
            statuses.append("pass")
        return statuses
    if clause_id == "A21":
        observations = _browser_observations(audit_result, "keyboard_navigation")
        if any(
            observation.get("status") == "potential_gap_observed"
            for observation in observations
        ):
            return ["fail"]
        return ["pass"] if observations else []
    if clause_id == "A22":
        observations = _browser_observations(audit_result, "keyboard_navigation")
        if any(
            int((observation.get("signals") or {}).get("suspected_focus_trap_count") or 0) > 0
            for observation in observations
        ):
            return ["fail"]
        return ["pass"] if observations else []
    if clause_id == "A25":
        media_items = _browser_media_items(audit_result)
        for item in media_items:
            if (item.get("autoplay") or item.get("loop")) and not item.get("controls"):
                return ["fail"]
        return ["pass"] if _browser_observations(audit_result, "rendered_media") else []
    if clause_id == "A24":
        observations = _browser_observations(audit_result, "time_limits")
        if any(
            int((observation.get("signals") or {}).get("meta_refresh_count") or 0) > 0
            or int((observation.get("signals") or {}).get("timer_region_count") or 0) > 0
            or int((observation.get("signals") or {}).get("countdown_text_candidate_count") or 0) > 0
            for observation in observations
        ):
            return []
        return ["pass"] if observations else []
    if clause_id == "A26":
        observations = _browser_observations(audit_result, "flashing_content")
        if any(
            int((observation.get("signals") or {}).get("rapid_animation_candidate_count") or 0) > 0
            for observation in observations
        ):
            return []
        return ["pass"] if observations else []
    if clause_id == "A32":
        observations = _browser_observations(audit_result, "rendered_structure")
        for observation in observations:
            signals = observation.get("signals") or {}
            has_empty_heading = any(
                not str(heading.get("text") or "").strip()
                for heading in signals.get("headings") or []
                if isinstance(heading, dict)
            )
            missing_label_count = sum(
                int(form.get("unlabeled_control_count") or 0)
                for form in signals.get("forms") or []
                if isinstance(form, dict)
            )
            if has_empty_heading or missing_label_count:
                return ["fail"]
        return _a32_allowed_final_statuses(audit_result)
    if clause_id == "A39":
        for observation in _browser_observations(audit_result, "regional_text_rendering"):
            signals = observation.get("signals") or {}
            if int(signals.get("potential_gap_sample_count") or 0) > 0:
                return ["fail"]
            for sample in signals.get("samples") or []:
                if isinstance(sample, dict) and sample.get("scripts") and not sample.get("lang"):
                    return ["fail"]
        return []
    if clause_id == "A50":
        observations = _browser_observations(audit_result, "live_region_status")
        if any(
            observation.get("status") == "potential_gap_observed"
            for observation in observations
        ):
            return ["fail"]
        return ["pass"] if observations else []
    if clause_id in {"A20", "A34", "A35", "A37", "A40", "A41"}:
        if any(
            observation.get("status") == "potential_gap_observed"
            or int((observation.get("signals") or {}).get("failed_count") or 0) > 0
            for observation in _browser_observations(audit_result, "safe_interactions")
        ):
            return ["fail"]
        return []
    scenario_by_clause = {
        "Q20": "browser_scenario:print",
        "A15": "browser_scenario:text_resize_200",
        "A17": "responsive_layout",
        "A19": "browser_scenario:text_spacing",
    }
    category = scenario_by_clause.get(clause_id)
    if category:
        if clause_id == "A17":
            if any(
                (observation.get("signals") or {}).get("overflow_viewports")
                for observation in _browser_observations(audit_result, category)
            ):
                return ["fail"]
            if (
                _browser_observations(audit_result, category)
                and _complete_rendered_public_scope(audit_result)
                and _has_narrow_reflow_viewport(audit_result)
            ):
                return ["pass"]
            return []
        observations = _browser_observations(audit_result, category)
        if any(observation.get("status") == "potential_gap_observed" for observation in observations):
            return ["fail"]
        return ["pass"] if observations else []
    return []


def _s02_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    url = str(audit_result.get("final_url") or audit_result.get("url") or audit_result.get("requested_url") or "")
    if url.casefold().startswith("http://"):
        return ["fail"]
    return []


def _l06_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    if any(
        (observation.get("signals") or {}).get("overflow_viewports")
        for observation in _browser_observations(audit_result, "responsive_layout")
    ):
        return ["fail"]
    if _browser_observations(audit_result, "responsive_layout") and _complete_rendered_public_scope(audit_result):
        return ["pass"]
    return []


def _l01_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    missing_core = [
        page
        for page in pages
        if not (page.get("signals") or {}).get("has_nav")
        or not (page.get("signals") or {}).get("has_search")
        or not (page.get("signals") or {}).get("has_sitemap_link")
    ]
    if missing_core:
        return ["fail"]
    classified = [
        page
        for page in pages
        if ((page.get("signals") or {}).get("page_classification") or {}).get("page_types")
    ]
    if classified and _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _l04_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = [
        page
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict)
    ]
    if not pages:
        return []
    if any(page.get("status") != "completed" for page in pages):
        return ["fail"]
    if any(
        page.get("response_time_ms") is not None
        and float(page.get("response_time_ms") or 0) > 5000
        for page in pages
    ):
        return ["fail"]
    return ["pass"]


def _l09_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    return ["fail", "pass"] if _completed_pages(audit_result) else []


def _l08_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    saw_indicator = False
    for page in pages:
        signals = page.get("signals") or {}
        indicators = signals.get("under_construction_indicators") or []
        if not indicators:
            continue
        saw_indicator = True
        title = str(signals.get("title") or "").casefold()
        if any(indicator in title for indicator in ("under construction", "coming soon", "work in progress")):
            return ["fail"]
        if int(signals.get("word_count") or 0) <= 50:
            return ["fail"]
    if saw_indicator:
        return []
    if pages and _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _l10_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    for page in pages:
        text = str((page.get("signals") or {}).get("visible_text_sample") or "")
        if any(marker in text for marker in LANGUAGE_QUALITY_MARKERS if marker.startswith(("\ufffd", "\u00e0", "\u00e2", "\u00c3"))):
            return ["fail"]
    if any(
        (page.get("signals") or {}).get("hindi_content_present")
        or int((page.get("signals") or {}).get("language_link_count") or 0) > 0
        for page in pages
    ):
        return ["pass"]
    return []


def _a49_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    rendered_checks = _accessibility_analysis_checks_for_clause(audit_result, "A49")
    if any(str(check.get("status") or "").casefold() == "fail" for check in rendered_checks):
        return ["fail"]
    static_gap_count = sum(
        int((page.get("signals") or {}).get("form_controls_missing_labels") or 0)
        + int((page.get("signals") or {}).get("iframes_missing_accessible_name_count") or 0)
        + int((page.get("signals") or {}).get("svg_missing_accessible_text_count") or 0)
        for page in pages
    )
    if static_gap_count:
        return ["fail"]
    if rendered_checks and _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _completed_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        page
        for page in (audit_result.get("crawl") or {}).get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    ]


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


def _a27_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    invalid_pages = [
        page
        for page in pages
        if not (page.get("signals") or {}).get("has_skip_navigation")
        or not (page.get("signals") or {}).get("skip_navigation_target_valid")
    ]
    if invalid_pages:
        return ["fail"]
    if _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


PLACEHOLDER_TITLES = {
    "untitled",
    "untitled document",
    "home",
    "homepage",
    "index",
    "new page",
}


def _a28_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    titles: list[str] = []
    for page in pages:
        title = str((page.get("signals") or {}).get("title") or "").strip()
        if not title or title.casefold() in PLACEHOLDER_TITLES:
            return ["fail"]
        titles.append(title.casefold())
    if len(titles) != len(set(titles)):
        return []
    if _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _a30_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    unnamed_link_count = sum(
        int((page.get("signals") or {}).get("unnamed_link_count") or 0)
        for page in pages
    )
    if unnamed_link_count:
        return ["fail"]
    generic_link_count = sum(
        int((page.get("signals") or {}).get("generic_link_count") or 0)
        for page in pages
    )
    if generic_link_count:
        return ["fail"]
    if pages:
        return ["pass"]
    return []


def _a31_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages or not _crawl_scope_exhausted(audit_result):
        return []
    pages_without_search = [
        page
        for page in pages
        if not bool((page.get("signals") or {}).get("has_search"))
    ]
    if pages_without_search:
        return []
    sitemap_pages = [
        page
        for page in pages
        if bool((page.get("signals") or {}).get("has_sitemap_link"))
        or "sitemap" in str(page.get("final_url") or page.get("requested_url") or "").casefold()
    ]
    pages_with_nav = [
        page
        for page in pages
        if bool((page.get("signals") or {}).get("has_nav"))
        or int((page.get("signals") or {}).get("link_count") or 0) >= 3
    ]
    secondary_way_count = int(bool(sitemap_pages)) + int(bool(pages_with_nav))
    if secondary_way_count == 0:
        return ["fail"]
    return ["pass"]


def _a42_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages_with_signatures: list[tuple[dict[str, Any], list[str]]] = []
    for page in _completed_pages(audit_result):
        hrefs: list[str] = []
        page_url = str(page.get("final_url") or page.get("requested_url") or "")
        for link in (page.get("signals") or {}).get("links") or []:
            if not isinstance(link, dict):
                continue
            href = _normalize_url(str(link.get("href") or ""), page_url)
            if href:
                hrefs.append(href)
        if hrefs:
            pages_with_signatures.append((page, hrefs[:10]))
    if len(pages_with_signatures) < 2:
        return []
    baseline_hrefs = pages_with_signatures[0][1]
    for _page, hrefs in pages_with_signatures[1:]:
        common_links = [href for href in baseline_hrefs if href in set(hrefs)]
        if len(common_links) < 3:
            continue
        baseline_order = [href for href in baseline_hrefs if href in common_links]
        current_order = [href for href in hrefs if href in common_links]
        if baseline_order != current_order:
            return ["fail"]
    if _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _a32_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    rendered_checks = _accessibility_analysis_checks_for_clause(audit_result, "A32")
    if any(str(check.get("status") or "").casefold() == "fail" for check in rendered_checks):
        return ["fail"]
    if any(str(check.get("status") or "").casefold() == "warning" for check in rendered_checks):
        return []
    for page in _completed_pages(audit_result):
        signals = page.get("signals") or {}
        has_empty_heading = any(
            not str(heading.get("text") or "").strip()
            for heading in signals.get("headings") or []
            if isinstance(heading, dict)
        )
        if has_empty_heading or int(signals.get("form_controls_missing_labels") or 0) > 0:
            return ["fail"]
        heading_structure = signals.get("heading_structure") or {}
        if (
            int(heading_structure.get("h1_count") or 0) == 0
            or int(heading_structure.get("level_skip_count") or 0) > 0
        ):
            return []
    if rendered_checks and _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _a38_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    axe_statuses = _accessibility_engine_allowed_final_statuses(audit_result, "A38")
    if axe_statuses:
        return axe_statuses
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    missing_pages = [
        page for page in pages if not str((page.get("signals") or {}).get("language") or "").strip()
    ]
    if missing_pages:
        return ["fail"]
    if _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _a44_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if pages:
        form_count = 0
        for page in pages:
            signals = page.get("signals") or {}
            forms = signals.get("forms") or []
            form_count += int(signals.get("form_count") or len(forms) or 0)
        if form_count == 0:
            return ["not_applicable"]
    for page in _completed_pages(audit_result):
        forms = [
            form
            for form in (page.get("signals") or {}).get("forms") or []
            if isinstance(form, dict)
        ]
        invalid_control_count = sum(int(form.get("invalid_control_count") or 0) for form in forms)
        described_control_count = sum(int(form.get("described_control_count") or 0) for form in forms)
        if invalid_control_count > 0 and described_control_count < invalid_control_count:
            return ["fail"]
    return []


def _a45_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    missing_label_count = sum(
        int((page.get("signals") or {}).get("form_controls_missing_labels") or 0)
        for page in pages
    )
    if missing_label_count:
        return ["fail"]
    if not _crawl_scope_exhausted(audit_result):
        return []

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
    if form_control_count > 0:
        return ["pass"]
    if form_count == 0:
        return ["not_applicable"]
    return []


def _a46_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if pages:
        form_count = 0
        for page in pages:
            signals = page.get("signals") or {}
            forms = signals.get("forms") or []
            form_count += int(signals.get("form_count") or len(forms) or 0)
        if form_count == 0:
            return ["not_applicable"]
    return []


Q19_AXE_TABLE_RULE_IDS = {
    "scope-attr-valid",
    "table-fake-caption",
    "td-has-header",
    "td-headers-attr",
    "th-has-data-cells",
}


def _q19_table_rules(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        rule
        for analysis in audit_result.get("external_accessibility_analyses") or []
        if isinstance(analysis, dict)
        for rule in analysis.get("rules") or []
        if isinstance(rule, dict) and str(rule.get("rule_id")) in Q19_AXE_TABLE_RULE_IDS
    ]


def _q19_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    table_count = sum(int((page.get("signals") or {}).get("table_count") or 0) for page in pages)
    table_rules = _q19_table_rules(audit_result)
    if any(rule.get("status") == "violation" for rule in table_rules):
        return ["fail"]
    if any(rule.get("status") == "incomplete" for rule in table_rules):
        return []
    if not _crawl_scope_exhausted(audit_result) or (table_count and not table_rules):
        return []
    if table_count:
        return ["pass"]
    return ["not_applicable"]


def _a48_allowed_final_statuses(audit_result: dict[str, Any]) -> list[str]:
    pages = _completed_pages(audit_result)
    if not pages:
        return []
    duplicate_pages = [
        page
        for page in pages
        if int((page.get("signals") or {}).get("duplicate_id_count") or 0) > 0
    ]
    if duplicate_pages:
        return ["fail"]
    if _crawl_scope_exhausted(audit_result):
        return ["pass"]
    return []


def _implemented_allowed_final_statuses(clause_id: str, audit_result: dict[str, Any]) -> list[str]:
    def with_accessibility_engine_failures(statuses: list[str]) -> list[str]:
        merged = list(statuses)
        if clause_id.startswith("A"):
            for status in _accessibility_engine_allowed_final_statuses(
                audit_result,
                clause_id,
            ):
                if status not in merged:
                    merged.append(status)
        return merged

    if clause_id in ACCESSIBILITY_ENGINE_FAILURE_ONLY_CLAUSES:
        return _accessibility_engine_allowed_final_statuses(audit_result, clause_id)
    if clause_id in BROWSER_FAILURE_ONLY_CLAUSES:
        return _browser_failure_allowed_final_statuses(audit_result, clause_id)
    if clause_id == "S02":
        return _s02_allowed_final_statuses(audit_result)
    if clause_id == "Q05":
        return _q05_allowed_final_statuses(audit_result)
    if clause_id == "Q01":
        return _q01_allowed_final_statuses(audit_result)
    if clause_id == "Q02":
        return _q02_allowed_final_statuses(audit_result)
    if clause_id == "Q03":
        return _q03_allowed_final_statuses(audit_result)
    if clause_id == "Q06":
        return _q06_allowed_final_statuses(audit_result)
    if clause_id == "Q07":
        return _q07_allowed_final_statuses(audit_result)
    if clause_id == "Q08":
        return _q08_allowed_final_statuses(audit_result)
    if clause_id == "Q09":
        return _q09_allowed_final_statuses(audit_result)
    if clause_id == "Q10":
        return _q10_allowed_final_statuses(audit_result)
    if clause_id == "Q11":
        return _q11_allowed_final_statuses(audit_result)
    if clause_id == "Q12":
        return _q12_allowed_final_statuses(audit_result)
    if clause_id == "Q14":
        return _q14_allowed_final_statuses(audit_result)
    if clause_id == "Q17":
        return _q17_allowed_final_statuses(audit_result)
    if clause_id == "Q18":
        return _q18_allowed_final_statuses(audit_result)
    if clause_id == "Q19":
        return _q19_allowed_final_statuses(audit_result)
    if clause_id == "Q21":
        return _q21_allowed_final_statuses(audit_result)
    if clause_id == "Q23":
        return _q23_allowed_final_statuses(audit_result)
    if clause_id == "Q24":
        return _q24_allowed_final_statuses(audit_result)
    if clause_id == "Q25":
        return _q25_allowed_final_statuses(audit_result)
    if clause_id == "A01":
        return with_accessibility_engine_failures(_a01_allowed_final_statuses(audit_result))
    if clause_id in {"A09", "A12", "A16", "A43"}:
        return with_accessibility_engine_failures(
            _public_text_screen_allowed_statuses(audit_result)
        )
    if clause_id == "A13":
        return with_accessibility_engine_failures(_a13_allowed_final_statuses(audit_result))
    if clause_id == "L07":
        return _l07_allowed_final_statuses(audit_result)
    if clause_id == "L01":
        return _l01_allowed_final_statuses(audit_result)
    if clause_id == "L04":
        return _l04_allowed_final_statuses(audit_result)
    if clause_id == "L06":
        return _l06_allowed_final_statuses(audit_result)
    if clause_id == "L09":
        return _l09_allowed_final_statuses(audit_result)
    if clause_id == "A27":
        return with_accessibility_engine_failures(_a27_allowed_final_statuses(audit_result))
    if clause_id == "A28":
        return with_accessibility_engine_failures(_a28_allowed_final_statuses(audit_result))
    if clause_id == "A30":
        return with_accessibility_engine_failures(_a30_allowed_final_statuses(audit_result))
    if clause_id == "A31":
        return with_accessibility_engine_failures(_a31_allowed_final_statuses(audit_result))
    if clause_id == "A32":
        return with_accessibility_engine_failures(_a32_allowed_final_statuses(audit_result))
    if clause_id == "A42":
        return with_accessibility_engine_failures(_a42_allowed_final_statuses(audit_result))
    if clause_id == "A38":
        return with_accessibility_engine_failures(_a38_allowed_final_statuses(audit_result))
    if clause_id == "A44":
        return with_accessibility_engine_failures(_a44_allowed_final_statuses(audit_result))
    if clause_id == "A45":
        return with_accessibility_engine_failures(_a45_allowed_final_statuses(audit_result))
    if clause_id == "A46":
        return with_accessibility_engine_failures(_a46_allowed_final_statuses(audit_result))
    if clause_id == "A48":
        return with_accessibility_engine_failures(_a48_allowed_final_statuses(audit_result))
    if clause_id == "A49":
        return with_accessibility_engine_failures(_a49_allowed_final_statuses(audit_result))
    if clause_id == "L08":
        return _l08_allowed_final_statuses(audit_result)
    if clause_id == "L10":
        return _l10_allowed_final_statuses(audit_result)
    return with_accessibility_engine_failures([])


def build_audit_execution_plan(
    audit_result: dict[str, Any],
    evidence_graph: dict[str, Any],
    matrix: dict[str, Any] | None = None,
) -> AuditExecutionPlan:
    matrix = matrix or load_automation_matrix()
    catalog = get_clause_catalog()
    completeness = assess_evidence_completeness(audit_result, evidence_graph, matrix)
    completeness_by_id = {
        str(clause["clause_id"]): clause
        for clause in completeness.clauses
    }
    evidence_ids_by_clause = _clause_evidence_ids(evidence_graph)
    clauses: list[ClauseExecutionPlan] = []

    for entry in matrix.get("entries") or []:
        clause_id = str(entry.get("clause_id") or "")
        clause = catalog.require(clause_id)
        readiness = completeness_by_id[clause_id]
        implementation_status = str(entry.get("implementation_status") or "planned")
        missing_channels = list(readiness.get("missing_judgement_input_channels") or [])
        evidence_allows_execution = bool(readiness.get("judgement_allowed"))
        clause_evidence_ids = evidence_ids_by_clause.get(clause_id, [])
        evidence_allows_bounded_execution = evidence_allows_execution or bool(clause_evidence_ids)
        execution_allowed = (
            implementation_status in {"implemented", "partially_implemented"}
            and evidence_allows_bounded_execution
        )
        allowed_final_statuses = []
        if implementation_status in {"implemented", "partially_implemented"}:
            allowed_final_statuses = _implemented_allowed_final_statuses(clause_id, audit_result)
            if implementation_status == "partially_implemented":
                allowed_final_statuses = [
                    status
                    for status in allowed_final_statuses
                    if status == "fail"
                    or (
                        status == "not_applicable"
                        and clause_id in BROWSER_FAILURE_ONLY_CLAUSES.union(
                            PUBLIC_SCOPE_PASS_CLAUSES,
                            ACCESSIBILITY_ENGINE_DIRECT_PASS_CLAUSES,
                        )
                    )
                    or (
                        status == "pass"
                        and clause_id in BROWSER_FAILURE_ONLY_CLAUSES.union(
                            PUBLIC_SCOPE_PASS_CLAUSES,
                            ACCESSIBILITY_ENGINE_DIRECT_PASS_CLAUSES,
                        )
                    )
                ]
        final_judgement_allowed = bool(
            implementation_status in {"implemented", "partially_implemented"}
            and allowed_final_statuses
            and (
                readiness.get("judgement_status") == "judgeable"
                or clause_evidence_ids
            )
        )
        confidence_ceiling = float(entry.get("confidence_ceiling") or 0.0)
        if implementation_status == "partially_implemented" and final_judgement_allowed:
            confidence_ceiling = min(confidence_ceiling, 0.8)
        disposition = _disposition(
            implementation_status,
            evidence_allows_bounded_execution,
            missing_channels,
        )
        limitations = list(entry.get("false_positive_risks") or [])
        if (
            implementation_status == "implemented"
            and readiness.get("judgement_status") == "judgeable"
            and not allowed_final_statuses
        ):
            limitations.append(
                "Clause-specific final judgement gates are not satisfied for this run."
            )
        if implementation_status == "partially_implemented":
            limitations.append(
                "The current checker covers only part of the official clause and cannot issue an unrestricted final judgement."
            )
        if missing_channels:
            limitations.append(
                "Required judgement input channels are missing: " + ", ".join(missing_channels)
            )
        clauses.append(
            ClauseExecutionPlan(
                clause_id=clause_id,
                domain=clause.domain.value,
                title=clause.title,
                official_statement=clause.statement,
                evaluator_action=clause.evaluator_action,
                reference=clause.gigw_reference,
                guideline_version=clause.guideline_version,
                catalog_record_hash=clause.catalog_record_hash,
                implementation_status=implementation_status,
                primary_method=str(entry.get("primary_method") or clause.check_method.value),
                required_evidence_channels=list(readiness.get("judgement_input_channels") or []),
                collected_evidence_channels=list(
                    readiness.get("collected_judgement_input_channels") or []
                ),
                missing_evidence_channels=missing_channels,
                evidence_ids=clause_evidence_ids,
                confidence_ceiling=confidence_ceiling,
                disposition=disposition,
                execution_allowed=execution_allowed,
                final_judgement_allowed=final_judgement_allowed,
                allowed_final_statuses=allowed_final_statuses,
                execution_reason=str(readiness.get("judgement_reason") or ""),
                limitations=list(dict.fromkeys(limitations)),
            )
        )

    disposition_counts = Counter(clause.disposition.value for clause in clauses)
    method_counts = Counter(clause.primary_method for clause in clauses)
    return AuditExecutionPlan(
        schema_version="1.0",
        clause_count=len(clauses),
        clauses=clauses,
        summary={
            "disposition_counts": dict(disposition_counts),
            "method_counts": dict(method_counts),
            "execution_allowed_count": sum(1 for clause in clauses if clause.execution_allowed),
            "final_judgement_allowed_count": sum(
                1 for clause in clauses if clause.final_judgement_allowed
            ),
            "failure_judgement_allowed_count": sum(
                1 for clause in clauses if "fail" in clause.allowed_final_statuses
            ),
            "evidence_linked_clause_count": sum(1 for clause in clauses if clause.evidence_ids),
            "planning_note": (
                "This plan controls clause execution readiness. It does not itself issue compliance judgements. "
                "A partial checker may execute, but it can never issue an unrestricted final judgement."
            ),
        },
    )
