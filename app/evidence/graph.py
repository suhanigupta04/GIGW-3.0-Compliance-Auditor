from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any


MAX_LINK_EVIDENCE_PER_PAGE = 100
MAX_IMAGE_EVIDENCE_PER_PAGE = 100
MAX_FORM_EVIDENCE_PER_PAGE = 50
MAX_SOCIAL_LINK_EVIDENCE_PER_PAGE = 50
MAX_LANGUAGE_LINK_EVIDENCE_PER_PAGE = 50
MAX_POLICY_LINK_EVIDENCE_PER_PAGE = 50
MAX_RENDERED_FOCUSABLE_EVIDENCE = 100
MAX_RENDERED_HEADING_EVIDENCE = 100
MAX_RENDERED_LANDMARK_EVIDENCE = 100
MAX_CONSOLE_EVIDENCE = 50
MAX_NETWORK_EVIDENCE = 500
MAX_DOCUMENT_PLAN_EVIDENCE = 500
MAX_DOCUMENT_FETCH_EVIDENCE = 500
MAX_LINK_CHECK_EVIDENCE = 500
MAX_TEXT_ARTIFACT_EVIDENCE = 500
MAX_SKIPPED_URL_EVIDENCE = 500
MAX_SITE_GROUP_EVIDENCE = 100
MAX_EXTERNAL_ACCESSIBILITY_RULES = 500
MAX_RENDERED_DISCOVERED_LINKS = 1000
MAX_SOFT_404_PAGE_EVIDENCE = 500
MAX_RENDERED_STRUCTURAL_EVIDENCE = 200
MAX_REGIONAL_TEXT_EVIDENCE = 100
MAX_MULTILINGUAL_PAIR_EVIDENCE = 500

SCALAR_SIGNAL_KEYS = (
    "title",
    "language",
    "meta_description",
    "meta_keywords",
    "visible_text_sample",
    "header_text_sample",
    "footer_text_sample",
    "has_national_emblem",
    "has_india_gov_reference",
    "has_last_updated",
    "hindi_content_present",
    "has_skip_navigation",
    "has_contact_link",
    "has_about_link",
    "has_help_link",
    "has_feedback_link",
    "has_sitemap_link",
    "has_search",
    "image_count",
    "images_missing_alt",
    "images_empty_alt",
    "form_count",
    "form_controls_missing_labels",
    "email_count",
    "phone_number_count",
    "link_count",
    "document_link_count",
    "media_element_count",
    "media_link_count",
    "media_without_captions_count",
    "media_without_transcript_count",
    "social_link_count",
    "language_link_count",
    "policy_link_count",
    "word_count",
    "heading_count",
    "heading_structure",
    "has_header",
    "has_footer",
    "has_nav",
    "has_main_landmark",
    "has_privacy_policy_link",
    "has_terms_link",
    "has_accessibility_statement_link",
    "has_grievance_link",
    "skip_navigation_target_valid",
    "generic_link_count",
    "new_tab_link_count",
    "new_tab_without_warning_count",
    "table_count",
    "data_tables_missing_caption_count",
    "data_table_headers_missing_scope_count",
    "iframe_count",
    "iframes_missing_accessible_name_count",
    "svg_count",
    "svg_missing_accessible_text_count",
    "canonical_url",
    "open_graph_tag_count",
    "schema_org_json_ld_count",
    "soft_404_suspected",
    "under_construction_indicators",
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _stable_id(prefix: str, *parts: object) -> str:
    raw = "|".join(str(part) for part in parts)
    return f"{prefix}_{sha256(raw.encode('utf-8')).hexdigest()[:16]}"


def _short_value(value: Any, limit: int = 300) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 3]}..."


@dataclass(frozen=True)
class EvidenceItem:
    evidence_type: str
    source_layer: str
    summary: str
    page_url: str | None = None
    key: str | None = None
    value: Any = None
    confidence: float = 1.0
    evidence_quality: str = "verified"
    collected_at: str = field(default_factory=_now_iso)
    metadata: dict[str, Any] = field(default_factory=dict)
    evidence_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        evidence_id = self.evidence_id or _stable_id(
            "ev",
            self.evidence_type,
            self.source_layer,
            self.page_url,
            self.key,
            self.summary,
            _short_value(self.value),
        )
        return {
            "evidence_id": evidence_id,
            "evidence_type": self.evidence_type,
            "source_layer": self.source_layer,
            "summary": self.summary,
            "page_url": self.page_url,
            "key": self.key,
            "value": self.value,
            "confidence": self.confidence,
            "evidence_quality": self.evidence_quality,
            "collected_at": self.collected_at,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class PageEvidence:
    requested_url: str | None
    final_url: str | None
    status: str
    depth: int | None = None
    source: str | None = None
    http_status_code: int | None = None
    content_type: str | None = None
    evidence_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        page_url = self.final_url or self.requested_url or ""
        return {
            "page_id": _stable_id("pg", page_url),
            "requested_url": self.requested_url,
            "final_url": self.final_url,
            "status": self.status,
            "depth": self.depth,
            "source": self.source,
            "http_status_code": self.http_status_code,
            "content_type": self.content_type,
            "evidence_ids": self.evidence_ids,
        }


@dataclass(frozen=True)
class ClauseEvidenceLink:
    clause_id: str
    status: str
    evidence_ids: list[str]
    confidence: float | None = None
    method: str | None = None
    automation_level: str | None = None
    mapping_basis: str = "scanner_output"

    def to_dict(self) -> dict[str, Any]:
        return {
            "clause_id": self.clause_id,
            "status": self.status,
            "evidence_ids": self.evidence_ids,
            "confidence": self.confidence,
            "method": self.method,
            "automation_level": self.automation_level,
            "mapping_basis": self.mapping_basis,
        }


def _add_evidence(
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
    item: EvidenceItem,
) -> str:
    item_dict = item.to_dict()
    items.append(item_dict)
    page_url = item_dict.get("page_url")
    key = item_dict.get("key")
    index.setdefault((page_url, key), []).append(item_dict["evidence_id"])
    return item_dict["evidence_id"]


def _page_url(page: dict[str, Any]) -> str | None:
    return page.get("final_url") or page.get("requested_url")


def _add_crawl_session_evidence(
    crawl: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not crawl:
        return []
    evidence_ids: list[str] = []
    audit_url = crawl.get("requested_url")
    session_signals = {
        "crawl.status": crawl.get("status"),
        "crawl.stop_reason": crawl.get("stop_reason"),
        "crawl.discovered_url_count": crawl.get("discovered_url_count"),
        "crawl.frontier_url_count": crawl.get("frontier_url_count"),
        "crawl.limits_reached": crawl.get("limits_reached") or [],
        "crawl.crawl_duration_seconds": crawl.get("crawl_duration_seconds"),
        "crawl.page_status_counts": crawl.get("page_status_counts") or {},
        "crawl.robots_status": (crawl.get("robots") or {}).get("status"),
        "crawl.sitemap_url_count": len(crawl.get("sitemap_urls") or []),
        "crawl.sitemap_file_count": len((crawl.get("sitemap_manifest") or {}).get("sitemap_files") or []),
    }
    for key, value in session_signals.items():
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="crawl_session",
                    source_layer="crawler",
                    page_url=audit_url,
                    key=key,
                    value=value,
                    confidence=1.0,
                    summary=f"Crawl session signal '{key}' = {_short_value(value)}.",
                    metadata={"signal": key},
                ),
            )
        )
    return evidence_ids


def _add_crawl_scope_evidence(
    crawl: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not crawl:
        return []
    audit_url = crawl.get("requested_url")
    evidence_ids: list[str] = []
    for skipped in (crawl.get("skipped_urls") or [])[:MAX_SKIPPED_URL_EVIDENCE]:
        if not isinstance(skipped, dict):
            continue
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="skipped_url",
                    source_layer="crawler",
                    page_url=skipped.get("parent_url") or audit_url,
                    key="crawl.skipped_url",
                    value=skipped.get("url"),
                    confidence=1.0,
                    summary=(
                        f"Skipped URL: {_short_value(skipped.get('url'))}; "
                        f"reason: {_short_value(skipped.get('reason'))}."
                    ),
                    metadata=skipped,
                ),
            )
        )
    frontier_count = int(crawl.get("frontier_url_count") or 0)
    if frontier_count:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="crawl_frontier_remaining",
                    source_layer="crawler",
                    page_url=audit_url,
                    key="crawl.frontier_url_count",
                    value=frontier_count,
                    confidence=1.0,
                    summary=f"{frontier_count} URL(s) remained queued when the crawl stopped.",
                    metadata={
                        "stop_reason": crawl.get("stop_reason"),
                        "limits_reached": crawl.get("limits_reached") or [],
                    },
                ),
            )
        )
    return evidence_ids


def _add_page_evidence(
    page: dict[str, Any],
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> PageEvidence:
    page_url = _page_url(page)
    evidence_ids: list[str] = []
    evidence_ids.append(
        _add_evidence(
            items,
            index,
            EvidenceItem(
                evidence_type="crawl_page",
                source_layer="crawler",
                page_url=page_url,
                key="crawl.status",
                value=page.get("status"),
                summary=f"Crawler recorded page status '{page.get('status')}'.",
                metadata={
                    "requested_url": page.get("requested_url"),
                    "final_url": page.get("final_url"),
                    "depth": page.get("depth"),
                    "source": page.get("source"),
                    "request_profile": page.get("request_profile"),
                },
            ),
        )
    )
    if page.get("error"):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="crawler_error",
                    source_layer="crawler",
                    page_url=page_url,
                    key="crawl.error",
                    value=page.get("error"),
                    confidence=1.0,
                    summary=f"Crawler error: {_short_value(page.get('error'))}",
                ),
            )
        )

    for key in (
        "http_status_code",
        "content_type",
        "response_bytes",
        "response_time_ms",
        "redirect_hop_count",
        "redirected_http_to_https",
    ):
        if page.get(key) is None:
            continue
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="http_response",
                    source_layer="crawler",
                    page_url=page_url,
                    key=f"crawl.{key}",
                    value=page.get(key),
                    summary=f"HTTP response signal '{key}' = {_short_value(page.get(key))}.",
                ),
            )
        )
    if page.get("redirect_chain"):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="redirect_chain",
                    source_layer="crawler",
                    page_url=page_url,
                    key="crawl.redirect_chain",
                    value=page.get("redirect_chain"),
                    summary=f"HTTP redirect chain contained {len(page.get('redirect_chain') or [])} hop(s).",
                ),
            )
        )

    for header, value in sorted((page.get("headers") or {}).items()):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="http_header",
                    source_layer="crawler",
                    page_url=page_url,
                    key=f"headers.{header}",
                    value=value,
                    summary=f"HTTP header '{header}' was observed.",
                ),
            )
        )

    signals = page.get("signals") or {}
    for key in SCALAR_SIGNAL_KEYS:
        if key in signals:
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="html_signal",
                        source_layer="static_html",
                        page_url=page_url,
                        key=f"signals.{key}",
                        value=signals.get(key),
                        summary=f"HTML signal '{key}' = {_short_value(signals.get(key))}.",
                        metadata={"signal": key},
                    ),
                )
            )

    if signals.get("page_classification"):
        classification = signals["page_classification"]
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="page_classification",
                    source_layer="crawler",
                    page_url=page_url,
                    key="signals.page_classification",
                    value=classification.get("primary_type"),
                    confidence=float(classification.get("confidence") or 0.0),
                    summary=f"Page classified as {classification.get('primary_type')}.",
                    metadata=classification,
                ),
            )
        )

    if signals.get("page_fingerprint"):
        fingerprint = signals["page_fingerprint"]
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="page_fingerprint",
                    source_layer="crawler",
                    page_url=page_url,
                    key="signals.page_fingerprint",
                    value=fingerprint.get("content_fingerprint"),
                    confidence=1.0,
                    summary="Page content and template fingerprints were generated.",
                    metadata=fingerprint,
                ),
            )
        )

    for index_number, link in enumerate((signals.get("links") or [])[:MAX_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="link",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"links.{index_number}",
                    value=link.get("href"),
                    summary=f"Link found: {_short_value(link.get('text') or link.get('href'))}",
                    metadata=link,
                ),
            )
        )

    for index_number, image in enumerate((signals.get("all_images") or [])[:MAX_IMAGE_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="image",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"images.{index_number}",
                    value=image.get("src"),
                    summary=f"Image found with alt={_short_value(image.get('alt'))}.",
                    metadata=image,
                ),
            )
        )

    for index_number, form in enumerate((signals.get("forms") or [])[:MAX_FORM_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="form",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"forms.{index_number}",
                    value=form.get("action"),
                    summary=f"Form found with {form.get('controls_missing_labels', 0)} unlabeled controls.",
                    metadata=form,
                ),
            )
        )

    for index_number, document in enumerate((signals.get("document_links") or [])[:MAX_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="document_link",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"documents.{index_number}",
                    value=document.get("url"),
                    summary=f"Document link found: {_short_value(document.get('link_text') or document.get('url'))}",
                    metadata=document,
                ),
            )
        )

    for index_number, media in enumerate((signals.get("media_elements") or [])[:MAX_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="media_element",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"media.{index_number}",
                    value=media.get("src") or media.get("tag"),
                    summary=f"Media element found: {_short_value(media.get('tag'))}.",
                    metadata=media,
                ),
            )
        )

    for index_number, link in enumerate((signals.get("social_links") or [])[:MAX_SOCIAL_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="social_link",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"social_links.{index_number}",
                    value=link.get("href"),
                    summary=f"Social media link found: {_short_value(link.get('text') or link.get('href'))}",
                    metadata=link,
                ),
            )
        )

    for index_number, link in enumerate((signals.get("language_links") or [])[:MAX_LANGUAGE_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="language_link",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"language_links.{index_number}",
                    value=link.get("href"),
                    summary=f"Language link found: {_short_value(link.get('text') or link.get('href'))}",
                    metadata=link,
                ),
            )
        )

    for index_number, link in enumerate((signals.get("policy_links") or [])[:MAX_POLICY_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="policy_link",
                    source_layer="static_html",
                    page_url=page_url,
                    key=f"policy_links.{index_number}",
                    value=link.get("href"),
                    summary=f"Policy/governance link found: {_short_value(link.get('text') or link.get('href'))}",
                    metadata=link,
                ),
            )
        )

    return PageEvidence(
        requested_url=page.get("requested_url"),
        final_url=page.get("final_url"),
        status=str(page.get("status", "unknown")),
        depth=page.get("depth"),
        source=page.get("source"),
        http_status_code=page.get("http_status_code"),
        content_type=page.get("content_type"),
        evidence_ids=evidence_ids,
    )


def _add_site_level_evidence(
    site_signals: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
    audit_url: str | None,
) -> list[str]:
    if not site_signals:
        return []
    evidence_ids: list[str] = []
    scalar_site_keys = (
        "crawled_page_count",
        "page_type_counts",
        "pages_by_type",
        "unique_content_fingerprint_count",
        "unique_template_fingerprint_count",
        "site_total_document_links",
        "site_total_media_elements",
        "site_total_media_links",
        "site_media_without_captions",
        "site_media_without_transcripts",
        "site_total_social_links",
        "site_total_language_links",
        "site_total_policy_links",
        "site_soft_404_suspected_count",
        "site_generic_link_count",
        "site_new_tab_without_warning_count",
        "site_average_response_time_ms",
        "site_has_header",
        "site_has_footer",
        "site_has_nav",
        "site_has_main_landmark",
        "site_has_contact_link",
        "site_has_about_link",
        "site_has_feedback_link",
        "site_has_help_link",
        "site_has_sitemap_link",
        "site_has_search",
        "site_hindi_content_present",
        "site_under_construction_indicators",
    )
    for key in scalar_site_keys:
        if key not in site_signals:
            continue
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="site_signal",
                    source_layer="crawler_site_aggregate",
                    page_url=audit_url,
                    key=f"site.{key}",
                    value=site_signals.get(key),
                    confidence=1.0,
                    summary=f"Site-level signal '{key}' = {_short_value(site_signals.get(key))}.",
                    metadata={"signal": key},
                ),
            )
        )

    for group in (site_signals.get("duplicate_content_groups") or [])[:MAX_SITE_GROUP_EVIDENCE]:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="duplicate_content_group",
                    source_layer="crawler_site_aggregate",
                    page_url=audit_url,
                    key="site.duplicate_content_group",
                    value=group.get("count"),
                    confidence=0.95,
                    summary=f"Duplicate content group found across {group.get('count')} page(s).",
                    metadata=group,
                ),
            )
        )

    for group in (site_signals.get("template_groups") or [])[:MAX_SITE_GROUP_EVIDENCE]:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="template_group",
                    source_layer="crawler_site_aggregate",
                    page_url=audit_url,
                    key="site.template_group",
                    value=group.get("count"),
                    confidence=0.95,
                    summary=f"Repeated page template group found across {group.get('count')} page(s).",
                    metadata=group,
                ),
            )
        )
    return evidence_ids


def _add_rendered_evidence(
    rendered_evidence: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not rendered_evidence:
        return []

    page_url = rendered_evidence.get("final_url")
    evidence_ids = [
        _add_evidence(
            items,
            index,
            EvidenceItem(
                evidence_type="rendered_page",
                source_layer="browser",
                page_url=page_url,
                key="render.status",
                value=rendered_evidence.get("status"),
                confidence=0.95 if rendered_evidence.get("status") == "completed" else 0.5,
                summary=f"Rendered evidence status '{rendered_evidence.get('status')}'.",
                metadata={
                    "title": rendered_evidence.get("title"),
                    "viewport": rendered_evidence.get("viewport"),
                    "error": rendered_evidence.get("error"),
                },
            ),
        )
    ]
    if rendered_evidence.get("screenshot_path"):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="screenshot",
                    source_layer="browser",
                    page_url=page_url,
                    key="render.screenshot",
                    value=rendered_evidence.get("screenshot_path"),
                    confidence=0.95,
                    summary="Rendered screenshot is available for visual checks.",
                ),
            )
        )
    if rendered_evidence.get("text_sample"):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_text_sample",
                    source_layer="browser",
                    page_url=page_url,
                    key="render.text_sample",
                    value=rendered_evidence.get("text_sample"),
                    confidence=0.9,
                    summary="Bounded rendered visible-text sample is available for NLP analysis.",
                    metadata={
                        "sample_character_count": len(str(rendered_evidence.get("text_sample") or "")),
                    },
                ),
            )
        )
    for index_number, sample in enumerate(
        (rendered_evidence.get("regional_text_evidence") or [])[:MAX_REGIONAL_TEXT_EVIDENCE],
        start=1,
    ):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="regional_text_rendering",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.regional_text.{index_number}",
                    value=sample.get("text"),
                    confidence=0.9,
                    summary=(
                        "Rendered Hindi/regional-language text evidence captured with computed font and layout geometry."
                    ),
                    metadata=sample,
                ),
            )
        )
    for index_number, snapshot in enumerate((rendered_evidence.get("responsive_snapshots") or [])[:10], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="responsive_snapshot",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.responsive.{index_number}",
                    value=snapshot.get("screenshot_path"),
                    confidence=0.95,
                    summary=f"Responsive screenshot captured for {snapshot.get('name')} viewport.",
                    metadata=snapshot,
                ),
            )
        )
    for index_number, scenario in enumerate((rendered_evidence.get("browser_scenarios") or [])[:10], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="browser_scenario",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.scenario.{scenario.get('name') or index_number}",
                    value=scenario.get("screenshot_path") or (scenario.get("layout") or {}).get("horizontal_overflow"),
                    confidence=0.85 if scenario.get("name") != "scenario_capture_error" else 0.2,
                    summary=f"Browser scenario captured: {scenario.get('name')}.",
                    metadata=scenario,
                ),
            )
        )
    for key, value in sorted((rendered_evidence.get("dom_summary") or {}).items()):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_dom_signal",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.dom_summary.{key}",
                    value=value,
                    confidence=0.95,
                    summary=f"Rendered DOM signal '{key}' = {_short_value(value)}.",
                    metadata={"signal": key},
                ),
            )
        )
    for key, value in sorted((rendered_evidence.get("rendered_signals") or {}).items()):
        if isinstance(value, list | dict):
            continue
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_html_signal",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.signals.{key}",
                    value=value,
                    confidence=0.9,
                    summary=f"Rendered HTML signal '{key}' = {_short_value(value)}.",
                    metadata={"signal": key},
                ),
            )
        )
    rendered_signal_collections = {
        "tables": ("rendered_table", "table", "caption"),
        "iframes": ("rendered_iframe", "iframe", "src"),
        "svg_images": ("rendered_svg", "svg", "title"),
        "skip_navigation_links": ("rendered_skip_navigation_link", "skip_navigation", "href"),
        "generic_links": ("rendered_generic_link", "generic_link", "href"),
        "new_tab_links_without_warning": ("rendered_unannounced_new_tab", "new_tab_without_warning", "href"),
        "file_links": ("rendered_document_link", "document_link", "href"),
    }
    rendered_signals = rendered_evidence.get("rendered_signals") or {}
    for collection_key, (evidence_type, key_name, value_key) in rendered_signal_collections.items():
        for index_number, record in enumerate(
            (rendered_signals.get(collection_key) or [])[:MAX_RENDERED_STRUCTURAL_EVIDENCE],
            start=1,
        ):
            if not isinstance(record, dict):
                continue
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type=evidence_type,
                        source_layer="browser",
                        page_url=page_url,
                        key=f"render.{key_name}.{index_number}",
                        value=record.get(value_key),
                        confidence=0.95,
                        summary=f"Rendered DOM {key_name.replace('_', ' ')} evidence was collected.",
                        metadata=record,
                    ),
                )
            )
    for index_number, heading in enumerate((rendered_evidence.get("headings") or [])[:MAX_RENDERED_HEADING_EVIDENCE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_heading",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.headings.{index_number}",
                    value=heading.get("text"),
                    confidence=0.95,
                    summary=f"Rendered heading h{heading.get('level')}: {_short_value(heading.get('text'))}",
                    metadata=heading,
                ),
            )
        )
    for index_number, landmark in enumerate((rendered_evidence.get("landmarks") or [])[:MAX_RENDERED_LANDMARK_EVIDENCE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_landmark",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.landmarks.{index_number}",
                    value=landmark.get("role") or landmark.get("tag"),
                    confidence=0.95,
                    summary=f"Rendered landmark found: {_short_value(landmark.get('role') or landmark.get('tag'))}.",
                    metadata=landmark,
                ),
            )
        )
    for index_number, focusable in enumerate((rendered_evidence.get("focusable_elements") or [])[:MAX_RENDERED_FOCUSABLE_EVIDENCE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_focusable",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.focusable.{index_number}",
                    value=focusable.get("text") or focusable.get("href") or focusable.get("tag"),
                    confidence=0.95,
                    summary=f"Rendered focusable element: {_short_value(focusable.get('text') or focusable.get('href') or focusable.get('tag'))}.",
                    metadata=focusable,
                ),
            )
        )
    for index_number, form in enumerate((rendered_evidence.get("forms") or [])[:MAX_FORM_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_form",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.forms.{index_number}",
                    value=form.get("action"),
                    confidence=0.95,
                    summary=f"Rendered form found with {form.get('unlabeled_control_count', 0)} unlabeled controls.",
                    metadata=form,
                ),
            )
        )
    for index_number, media in enumerate((rendered_evidence.get("media_elements") or [])[:MAX_LINK_EVIDENCE_PER_PAGE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_media",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.media.{index_number}",
                    value=media.get("src") or media.get("tag"),
                    confidence=0.95,
                    summary=f"Rendered media element found: {_short_value(media.get('tag'))}.",
                    metadata=media,
                ),
            )
        )
    for index_number, event in enumerate((rendered_evidence.get("network_events") or [])[:MAX_NETWORK_EVIDENCE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_network_event",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.network.{index_number}",
                    value=event.get("status") or event.get("failure") or event.get("event"),
                    confidence=0.9,
                    summary=(
                        f"Rendered network {event.get('event')}: "
                        f"{_short_value(event.get('method'))} {_short_value(event.get('url'))} "
                        f"status={_short_value(event.get('status'))}."
                    ),
                    metadata=event,
                ),
            )
        )
    interaction_trace = rendered_evidence.get("interaction_trace") or {}
    if interaction_trace:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="browser_interaction_trace",
                    source_layer="browser",
                    page_url=page_url,
                    key="render.interaction_trace",
                    value=interaction_trace.get("status"),
                    confidence=0.9,
                    summary="Safe browser interaction trace was captured.",
                    metadata=interaction_trace,
                ),
            )
        )
    for index_number, message in enumerate((rendered_evidence.get("console_messages") or [])[:MAX_CONSOLE_EVIDENCE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="console_message",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.console.{index_number}",
                    value=message.get("text"),
                    confidence=0.9,
                    summary=f"Browser console {message.get('type')}: {_short_value(message.get('text'))}.",
                    metadata=message,
                ),
            )
        )
    for index_number, error in enumerate((rendered_evidence.get("page_errors") or [])[:MAX_CONSOLE_EVIDENCE], start=1):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="page_error",
                    source_layer="browser",
                    page_url=page_url,
                    key=f"render.page_errors.{index_number}",
                    value=error,
                    confidence=0.95,
                    summary=f"Rendered page error: {_short_value(error)}.",
                ),
            )
        )
    if rendered_evidence.get("accessibility_snapshot"):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="accessibility_snapshot",
                    source_layer="browser",
                    page_url=page_url,
                    key="render.accessibility_snapshot",
                    value="available",
                    confidence=0.85,
                    summary="Browser accessibility snapshot is available.",
                    metadata={"snapshot": rendered_evidence.get("accessibility_snapshot")},
                ),
            )
        )
    return evidence_ids


def _add_accessibility_analysis_evidence(
    accessibility_analysis: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not accessibility_analysis:
        return []
    evidence_ids: list[str] = []
    for check in accessibility_analysis.get("checks") or []:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="accessibility_check",
                    source_layer="accessibility_engine",
                    page_url=None,
                    key=f"accessibility.{check.get('check_id')}",
                    value=check.get("status"),
                    confidence=float(check.get("confidence") or 0.0),
                    summary=f"{check.get('title')}: {check.get('evidence')}",
                    metadata=check,
                ),
            )
        )
    return evidence_ids


def _add_external_accessibility_evidence(
    external_accessibility_analyses: list[dict[str, Any]] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    evidence_ids: list[str] = []
    remaining = MAX_EXTERNAL_ACCESSIBILITY_RULES
    for analysis in external_accessibility_analyses or []:
        if not isinstance(analysis, dict) or remaining <= 0:
            continue
        page_url = analysis.get("page_url")
        for rule in analysis.get("rules") or []:
            if remaining <= 0:
                break
            remaining -= 1
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="external_accessibility_rule",
                        source_layer="external_accessibility_engine",
                        page_url=rule.get("page_url") or page_url,
                        key=f"external_accessibility.{rule.get('rule_id')}",
                        value=rule.get("status"),
                        confidence=0.9 if rule.get("status") in {"violation", "pass"} else 0.75,
                        summary=(
                            f"{rule.get('engine')} rule {rule.get('rule_id')} "
                            f"reported {rule.get('status')}: {_short_value(rule.get('title'))}."
                        ),
                        metadata=rule,
                    ),
                )
            )
    return evidence_ids


def _add_document_evidence_plan(
    document_evidence_plan: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not document_evidence_plan:
        return []
    evidence_ids: list[str] = []
    for document in (document_evidence_plan.get("documents") or [])[:MAX_DOCUMENT_PLAN_EVIDENCE]:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="document_evidence_plan",
                    source_layer="document_inventory",
                    page_url=document.get("source_page_url"),
                    key=f"document_plan.{document.get('document_id')}",
                    value=document.get("url"),
                    confidence=1.0,
                    summary=(
                        f"Document queued for future extraction via "
                        f"{document.get('planned_method')}; content not extracted."
                    ),
                    metadata=document,
                ),
            )
        )
    return evidence_ids


def _add_document_fetch_evidence(
    document_fetch: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not document_fetch:
        return []
    evidence_ids: list[str] = []
    for document in (document_fetch.get("documents") or [])[:MAX_DOCUMENT_FETCH_EVIDENCE]:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="document_artifact",
                    source_layer="document_fetcher",
                    page_url=document.get("source_page_url"),
                    key=f"document_fetch.{document.get('document_id')}",
                    value=document.get("local_path") or document.get("url"),
                    confidence=0.95 if document.get("status") == "fetched" else 0.5,
                    summary=(
                        f"Document fetch status {document.get('status')}: "
                        f"{_short_value(document.get('url'))}"
                    ),
                    metadata=document,
                ),
            )
        )
        if document.get("text_sample"):
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="document_text_sample",
                        source_layer="document_extractor",
                        page_url=document.get("source_page_url"),
                        key=f"document_text.{document.get('document_id')}",
                        value=document.get("text_sample"),
                        confidence=0.85,
                        summary=(
                            f"Extracted document text sample from "
                            f"{_short_value(document.get('url'))}."
                        ),
                        metadata={
                            "document_id": document.get("document_id"),
                            "url": document.get("url"),
                            "extraction_method": document.get("extraction_method"),
                            "extraction_status": document.get("extraction_status"),
                            "text_artifact_path": document.get("text_artifact_path"),
                            "extracted_text_length": document.get("extracted_text_length"),
                            "page_count": document.get("page_count"),
                        },
                    ),
                )
            )
        pdf_accessibility = (document.get("extraction_metadata") or {}).get("pdf_accessibility")
        if pdf_accessibility:
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="pdf_accessibility_metadata",
                        source_layer="document_extractor",
                        page_url=document.get("source_page_url"),
                        key=f"pdf_accessibility.{document.get('document_id')}",
                        value=pdf_accessibility.get("tagged_pdf_indicated"),
                        confidence=0.9,
                        summary=(
                            "PDF structural accessibility metadata was inspected without claiming "
                            "that metadata alone proves accessibility."
                        ),
                        metadata={
                            "document_id": document.get("document_id"),
                            "url": document.get("url"),
                            **pdf_accessibility,
                        },
                    ),
                )
            )
        text_layer = (document.get("extraction_metadata") or {}).get("text_layer")
        if text_layer:
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="document_text_layer_metadata",
                        source_layer="document_extractor",
                        page_url=document.get("source_page_url"),
                        key=f"document_text_layer.{document.get('document_id')}",
                        value=text_layer.get("text_source"),
                        confidence=0.9,
                        summary="Document text-layer and OCR provenance metadata was recorded.",
                        metadata={
                            "document_id": document.get("document_id"),
                            "url": document.get("url"),
                            **text_layer,
                        },
                    ),
                )
            )
    return evidence_ids


def _add_link_check_evidence(
    link_check: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not link_check:
        return []
    evidence_ids: list[str] = []
    for link in (link_check.get("links") or [])[:MAX_LINK_CHECK_EVIDENCE]:
        source_pages = link.get("source_pages") or []
        page_url = source_pages[0] if source_pages else None
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="link_status",
                    source_layer="link_checker",
                    page_url=page_url,
                    key=f"link_check.{link.get('status')}",
                    value=link.get("url"),
                    confidence=0.95 if link.get("status") in {"ok", "broken"} else 0.75,
                    summary=(
                        f"Link check {link.get('status')}: {_short_value(link.get('url'))} "
                        f"HTTP={link.get('http_status_code')}."
                    ),
                    metadata=link,
                ),
            )
        )
    return evidence_ids


def _add_browser_observation_evidence(
    browser_evidence: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not browser_evidence:
        return []
    evidence_ids: list[str] = []
    for observation in (browser_evidence.get("observations") or [])[:200]:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="browser_observation",
                    source_layer="browser_clause_evidence",
                    page_url=observation.get("page_url"),
                    key=f"browser_observation.{observation.get('category')}",
                    value=observation.get("status"),
                    confidence=float(observation.get("confidence") or 0.0),
                    summary=observation.get("summary") or "",
                    metadata=observation,
                ),
            )
        )
    return evidence_ids


def _add_multilingual_pair_evidence(
    manifest: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not manifest:
        return []
    evidence_ids: list[str] = []
    for pair in (manifest.get("pairs") or [])[:MAX_MULTILINGUAL_PAIR_EVIDENCE]:
        if not isinstance(pair, dict):
            continue
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="multilingual_page_pair",
                    source_layer="multilingual_pair_manifest",
                    page_url=pair.get("source_url"),
                    key=f"multilingual_pair.{pair.get('status') or 'unknown'}",
                    value=pair.get("target_url"),
                    confidence=float(pair.get("relation_confidence") or 0.0),
                    summary=(
                        f"Explicit language-link relation from {_short_value(pair.get('source_url'))} "
                        f"to {_short_value(pair.get('target_url'))}; status={pair.get('status')}."
                    ),
                    metadata=pair,
                ),
            )
        )
    return evidence_ids


def _add_rendered_link_discovery_evidence(
    rendered_link_discovery: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not rendered_link_discovery:
        return []
    evidence_ids: list[str] = []
    for link in (rendered_link_discovery.get("internal_rendered_only_links") or [])[:MAX_RENDERED_DISCOVERED_LINKS]:
        source_pages = link.get("source_pages") or []
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="rendered_discovered_link",
                    source_layer="browser",
                    page_url=source_pages[0] if source_pages else None,
                    key="render.rendered_only_internal_link",
                    value=link.get("url"),
                    confidence=0.95,
                    summary=f"Rendered DOM exposed an internal link not found by the static crawl: {_short_value(link.get('url'))}.",
                    metadata=link,
                ),
            )
        )
    return evidence_ids


def _add_soft_404_evidence(
    soft_404_evidence: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not soft_404_evidence:
        return []
    evidence_ids: list[str] = []
    baseline = soft_404_evidence.get("baseline") or {}
    baseline_url = baseline.get("final_url") or baseline.get("requested_url")
    evidence_ids.append(
        _add_evidence(
            items,
            index,
            EvidenceItem(
                evidence_type="soft_404_baseline",
                source_layer="soft_404_probe",
                page_url=baseline_url,
                key="soft_404.baseline",
                value=baseline.get("soft_response_suspected"),
                confidence=0.95 if soft_404_evidence.get("status") == "completed" else 0.5,
                evidence_quality="verified" if soft_404_evidence.get("status") == "completed" else "partial",
                summary=(
                    "Controlled same-host missing-path baseline was collected for conservative "
                    "soft-404 confirmation."
                ),
                metadata=baseline,
            ),
        )
    )
    for page in (soft_404_evidence.get("pages") or [])[:MAX_SOFT_404_PAGE_EVIDENCE]:
        status = page.get("status")
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="soft_404_page_assessment",
                    source_layer="soft_404_probe",
                    page_url=page.get("page_url"),
                    key=f"soft_404.{status}",
                    value=status,
                    confidence=0.95 if status == "confirmed_template_match" else 0.55,
                    evidence_quality="verified" if status == "confirmed_template_match" else "inferred",
                    summary=(
                        "Soft-404 template match confirmed against controlled baseline."
                        if status == "confirmed_template_match"
                        else "Page contains a soft-404 phrase signal, but template confirmation is unavailable."
                    ),
                    metadata=page,
                ),
            )
        )
    return evidence_ids


def _add_text_artifact_evidence(
    artifact_manifest: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not artifact_manifest:
        return []
    evidence_ids: list[str] = []
    for snapshot in (artifact_manifest.get("text_snapshots") or [])[:MAX_TEXT_ARTIFACT_EVIDENCE]:
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="page_text_artifact",
                    source_layer="artifact_store",
                    page_url=snapshot.get("page_url"),
                    key="artifacts.page_text",
                    value=snapshot.get("path"),
                    confidence=1.0,
                    summary=(
                        "Clean bounded page-text artifact is available for NLP judgement "
                        "and separate retrieval-grounded clause context."
                    ),
                    metadata=snapshot,
                ),
            )
        )
    return evidence_ids


def _add_security_evidence(
    security_evidence: dict[str, Any] | None,
    items: list[dict[str, Any]],
    index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    if not security_evidence:
        return []
    tls = security_evidence.get("tls") or {}
    headers = security_evidence.get("headers") or {}
    page_url = tls.get("url")
    evidence_ids: list[str] = []
    for page in headers.get("pages") or []:
        header_page_url = page.get("page_url")
        for header_name, header_value in (page.get("present") or {}).items():
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="security_header",
                        source_layer="security_passive",
                        page_url=header_page_url,
                        key=f"security.headers.{header_name}",
                        value=header_value,
                        confidence=0.95,
                        summary=f"Security header '{header_name}' was present.",
                        metadata={"header": header_name},
                    ),
                )
            )
        for header_name in page.get("missing") or []:
            evidence_ids.append(
                _add_evidence(
                    items,
                    index,
                    EvidenceItem(
                        evidence_type="security_header_missing",
                        source_layer="security_passive",
                        page_url=header_page_url,
                        key=f"security.headers.{header_name}",
                        value="missing",
                        confidence=0.9,
                        summary=f"Security header '{header_name}' was missing.",
                        metadata={"header": header_name},
                    ),
                )
            )
    for key in ("status", "tls_version", "cipher", "certificate"):
        value = tls.get(key)
        if value is None:
            continue
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="tls_metadata",
                    source_layer="security_passive",
                    page_url=page_url,
                    key=f"security.tls.{key}",
                    value=value,
                    confidence=0.95 if tls.get("status") == "completed" else 0.5,
                    summary=f"TLS metadata '{key}' = {_short_value(value)}.",
                    metadata={"hostname": tls.get("hostname"), "port": tls.get("port")},
                ),
            )
        )
    if tls.get("error"):
        evidence_ids.append(
            _add_evidence(
                items,
                index,
                EvidenceItem(
                    evidence_type="security_probe_error",
                    source_layer="security_passive",
                    page_url=page_url,
                    key="security.tls.error",
                    value=tls.get("error"),
                    confidence=0.8,
                    summary=f"TLS probe error: {_short_value(tls.get('error'))}",
                ),
            )
        )
    return evidence_ids


def _location_candidate_ids(
    location: dict[str, Any],
    evidence_index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    page_url = location.get("page_url")
    signal = location.get("signal")
    evidence_ids: list[str] = []

    def add_key(key: str) -> None:
        evidence_ids.extend(evidence_index.get((page_url, key), []))

    def add_prefix(prefix: str) -> None:
        for (indexed_page_url, key), indexed_ids in evidence_index.items():
            if indexed_page_url == page_url and key and key.startswith(prefix):
                evidence_ids.extend(indexed_ids)

    if signal:
        add_key(f"signals.{signal}")
        add_key(f"render.signals.{signal}")
    evidence_type = location.get("evidence_type")
    if evidence_type == "url_policy":
        add_key("crawl.status")
    if evidence_type == "backend_evidence_required":
        add_key("crawl.status")
    if evidence_type == "visual_review_target":
        add_key("render.status")
        add_key("render.screenshot")
        add_prefix("render.dom_summary.")
        add_prefix("images.")
    if evidence_type == "text_review_target":
        add_key("signals.visible_text_sample")
        add_key("signals.word_count")
        add_key("render.status")
        add_prefix("render.signals.")
        add_prefix("render.headings.")
        add_prefix("links.")
        add_prefix("document_text.")
    if evidence_type in {"browser_observation", "browser_check_target"}:
        add_key("render.status")
        if signal:
            add_key(f"browser_observation.{signal}")
        else:
            add_prefix("browser_observation.")
        add_prefix("render.dom_summary.")
        add_prefix("render.focusable.")
        add_prefix("render.responsive.")
        add_prefix("render.scenario.")
        add_key("render.interaction_trace")
    if evidence_type == "audit_scope":
        add_key("crawl.status")
        add_key("signals.page_classification")
        add_key("signals.page_fingerprint")
        add_prefix("site.")
        add_prefix("link_check.")
    if evidence_type in {"page_signal", "missing_page_signal"} and not evidence_ids:
        add_key("crawl.status")
    return list(dict.fromkeys(evidence_ids))


def _semantic_clause_candidate_ids(
    clause_id: str,
    items: list[dict[str, Any]],
    evidence_index: dict[tuple[str | None, str | None], list[str]],
) -> list[str]:
    """Add tightly scoped semantic evidence that a basic scanner location cannot express."""

    page_type_by_clause = {
        "Q09": ("about", "about"),
        "Q10": ("contact", "contact"),
    }
    if clause_id == "L08":
        evidence_ids: list[str] = []
        evidence_ids.extend(evidence_index.get((None, "site.site_under_construction_indicators"), []))
        for (page_url, key), indexed_ids in evidence_index.items():
            if key in {
                "crawl.status",
                "site.crawled_page_count",
                "site.site_under_construction_indicators",
            }:
                evidence_ids.extend(indexed_ids)
            if key != "signals.under_construction_indicators":
                continue
            evidence_ids.extend(indexed_ids)
            item_values = [
                item.get("value")
                for item in items
                if item.get("page_url") == page_url
                and item.get("key") == "signals.under_construction_indicators"
            ]
            if not any(item_values):
                continue
            for related_key in (
                "signals.title",
                "signals.visible_text_sample",
                "signals.word_count",
                "render.text_sample",
            ):
                evidence_ids.extend(evidence_index.get((page_url, related_key), []))
        for item in items:
            if item.get("evidence_type") != "link":
                continue
            metadata = item.get("metadata") or {}
            haystack = f"{metadata.get('text') or ''} {metadata.get('href') or ''}".lower()
            if any(marker in haystack for marker in ("under-construction", "under construction", "coming-soon", "coming soon", "placeholder")):
                evidence_ids.append(str(item.get("evidence_id")))
        return list(dict.fromkeys(evidence_ids))
    if clause_id == "L10":
        evidence_ids = []
        for item in items:
            if item.get("evidence_type") in {
                "multilingual_page_pair",
                "regional_text_rendering",
                "language_link",
            }:
                evidence_ids.append(str(item.get("evidence_id")))
        evidence_ids.extend(
            evidence_index.get((None, "site.site_hindi_content_present"), [])
        )
        evidence_ids.extend(
            evidence_index.get((None, "site.site_total_language_links"), [])
        )
        return list(dict.fromkeys(evidence_ids))

    if clause_id not in page_type_by_clause:
        return []

    page_type, link_marker = page_type_by_clause[clause_id]
    semantic_page_urls = {
        str(item.get("page_url"))
        for item in items
        if item.get("key") == "signals.page_classification"
        and page_type in ((item.get("metadata") or {}).get("page_types") or [])
        and item.get("page_url")
    }
    evidence_ids: list[str] = []
    for page_url in sorted(semantic_page_urls):
        for key in (
            "signals.title",
            "signals.visible_text_sample",
            "signals.word_count",
            "signals.has_last_updated",
            "signals.email_count",
            "signals.phone_number_count",
            "render.text_sample",
            "render.status",
        ):
            evidence_ids.extend(evidence_index.get((page_url, key), []))
        for (indexed_page_url, key), indexed_ids in evidence_index.items():
            if indexed_page_url == page_url and key and key.startswith("render.headings."):
                evidence_ids.extend(indexed_ids)
    for item in items:
        if item.get("evidence_type") != "link":
            continue
        metadata = item.get("metadata") or {}
        haystack = f"{metadata.get('text') or ''} {metadata.get('href') or ''}".lower()
        if link_marker in haystack:
            evidence_ids.append(str(item.get("evidence_id")))
    return list(dict.fromkeys(evidence_ids))


def _add_clause_links(
    findings: list[dict[str, Any]],
    items: list[dict[str, Any]],
    evidence_index: dict[tuple[str | None, str | None], list[str]],
) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for finding in findings:
        page_url = None
        evidence_locations = finding.get("evidence_locations") or []
        if evidence_locations and isinstance(evidence_locations[0], dict):
            page_url = evidence_locations[0].get("page_url")
        finding_evidence_id = _add_evidence(
            items,
            evidence_index,
            EvidenceItem(
                evidence_type="finding_evidence",
                source_layer="scanner",
                page_url=page_url,
                key=f"findings.{finding.get('clause_id')}",
                value=finding.get("evidence"),
                confidence=float(finding.get("confidence") or 0.0),
                summary=_short_value(finding.get("evidence") or "No finding evidence text."),
                metadata={
                    "clause_id": finding.get("clause_id"),
                    "status": finding.get("status"),
                    "manual_review_reason": finding.get("manual_review_reason"),
                    "evidence_locations": evidence_locations,
                },
            ),
        )
        mapped_ids = [finding_evidence_id]
        for location in evidence_locations:
            if isinstance(location, dict):
                mapped_ids.extend(_location_candidate_ids(location, evidence_index))
        mapped_ids.extend(
            _semantic_clause_candidate_ids(
                str(finding.get("clause_id")),
                items,
                evidence_index,
            )
        )
        deduped_ids = list(dict.fromkeys(mapped_ids))
        links.append(
            ClauseEvidenceLink(
                clause_id=str(finding.get("clause_id")),
                status=str(finding.get("status")),
                evidence_ids=deduped_ids,
                confidence=finding.get("confidence"),
                method=finding.get("method"),
                automation_level=finding.get("automation_level"),
                mapping_basis="scanner_evidence_locations",
            ).to_dict()
        )
    return links


def _add_external_accessibility_clause_links(
    items: list[dict[str, Any]],
    existing_links: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Link axe pass/inapplicable evidence to clauses without creating findings.

    Violations and incomplete axe rules already become conservative findings via
    the accessibility engine executor. Passing axe rules are weaker: they prove
    that an engine rule passed on a rendered sample, not that the whole official
    GIGW clause passed. Linking them here makes the evidence available to the
    execution plan and AI task layer while preserving that distinction.
    """

    linked_clause_ids = {
        str(link.get("clause_id"))
        for link in existing_links
        if isinstance(link, dict) and link.get("clause_id")
    }
    evidence_by_clause: dict[str, list[str]] = {}
    status_by_clause: dict[str, set[str]] = {}
    for item in items:
        if item.get("evidence_type") != "external_accessibility_rule":
            continue
        metadata = item.get("metadata") or {}
        status = str(metadata.get("status") or item.get("value") or "")
        if status not in {"pass", "inapplicable"}:
            continue
        evidence_id = str(item.get("evidence_id") or "")
        if not evidence_id:
            continue
        for clause_id in metadata.get("related_gigw_clauses") or []:
            clause_key = str(clause_id)
            if not clause_key or clause_key in linked_clause_ids:
                continue
            evidence_by_clause.setdefault(clause_key, []).append(evidence_id)
            status_by_clause.setdefault(clause_key, set()).add(status)

    links: list[dict[str, Any]] = []
    for clause_id, evidence_ids in sorted(evidence_by_clause.items()):
        statuses = status_by_clause.get(clause_id, set())
        link_status = (
            "supporting_pass_evidence"
            if statuses == {"pass"}
            else "supporting_inapplicable_evidence"
            if statuses == {"inapplicable"}
            else "supporting_mixed_axe_evidence"
        )
        links.append(
            ClauseEvidenceLink(
                clause_id=clause_id,
                status=link_status,
                evidence_ids=list(dict.fromkeys(evidence_ids)),
                confidence=0.9,
                method="accessibility_engine",
                automation_level="external_tool",
                mapping_basis="external_accessibility_wcag_supporting_evidence",
            ).to_dict()
        )
    return links


def build_evidence_graph(
    crawl: dict[str, Any] | None,
    findings: list[dict[str, Any]],
    rendered_evidence: dict[str, Any] | None = None,
    accessibility_analysis: dict[str, Any] | None = None,
    document_evidence_plan: dict[str, Any] | None = None,
    document_fetch: dict[str, Any] | None = None,
    link_check: dict[str, Any] | None = None,
    browser_evidence: dict[str, Any] | None = None,
    artifact_manifest: dict[str, Any] | None = None,
    security_evidence: dict[str, Any] | None = None,
    rendered_pages: list[dict[str, Any]] | None = None,
    accessibility_analyses: list[dict[str, Any]] | None = None,
    external_accessibility_analyses: list[dict[str, Any]] | None = None,
    rendered_link_discovery: dict[str, Any] | None = None,
    rendered_route_crawl: dict[str, Any] | None = None,
    language_target_crawl: dict[str, Any] | None = None,
    soft_404_evidence: dict[str, Any] | None = None,
    site_signals: dict[str, Any] | None = None,
    multilingual_pair_manifest: dict[str, Any] | None = None,
    audit_url: str | None = None,
) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    evidence_index: dict[tuple[str | None, str | None], list[str]] = {}
    pages: list[dict[str, Any]] = []

    _add_crawl_session_evidence(crawl, items, evidence_index)
    _add_crawl_scope_evidence(crawl, items, evidence_index)
    for page in (crawl or {}).get("pages", []) or []:
        if isinstance(page, dict):
            pages.append(_add_page_evidence(page, items, evidence_index).to_dict())
    for page in (rendered_route_crawl or {}).get("pages", []) or []:
        if isinstance(page, dict):
            pages.append(_add_page_evidence(page, items, evidence_index).to_dict())
    for page in (language_target_crawl or {}).get("pages", []) or []:
        if isinstance(page, dict):
            pages.append(_add_page_evidence(page, items, evidence_index).to_dict())
    _add_site_level_evidence(site_signals, items, evidence_index, audit_url or (crawl or {}).get("requested_url"))

    if rendered_pages:
        for rendered_page in rendered_pages:
            _add_rendered_evidence(rendered_page, items, evidence_index)
    else:
        _add_rendered_evidence(rendered_evidence, items, evidence_index)
    if accessibility_analyses:
        for analysis in accessibility_analyses:
            _add_accessibility_analysis_evidence(analysis, items, evidence_index)
    else:
        _add_accessibility_analysis_evidence(accessibility_analysis, items, evidence_index)
    _add_external_accessibility_evidence(external_accessibility_analyses, items, evidence_index)
    _add_document_evidence_plan(document_evidence_plan, items, evidence_index)
    _add_document_fetch_evidence(document_fetch, items, evidence_index)
    _add_link_check_evidence(link_check, items, evidence_index)
    _add_browser_observation_evidence(browser_evidence, items, evidence_index)
    _add_multilingual_pair_evidence(multilingual_pair_manifest, items, evidence_index)
    _add_rendered_link_discovery_evidence(rendered_link_discovery, items, evidence_index)
    _add_soft_404_evidence(soft_404_evidence, items, evidence_index)
    _add_text_artifact_evidence(artifact_manifest, items, evidence_index)
    _add_security_evidence(security_evidence, items, evidence_index)
    clause_links = _add_clause_links(findings, items, evidence_index)
    clause_links.extend(_add_external_accessibility_clause_links(items, clause_links))
    evidence_type_counts = Counter(str(item.get("evidence_type")) for item in items)
    source_layer_counts = Counter(str(item.get("source_layer")) for item in items)
    skipped_reason_counts = Counter(
        str(skipped.get("reason", "unknown"))
        for skipped in (crawl or {}).get("skipped_urls", []) or []
        if isinstance(skipped, dict)
    )

    return {
        "schema_version": "1.0",
        "generated_at": _now_iso(),
        "audit_url": audit_url or (crawl or {}).get("requested_url"),
        "pages": pages,
        "evidence_items": items,
        "clause_evidence_links": clause_links,
        "summary": {
            "page_count": len(pages),
            "completed_page_count": sum(1 for page in pages if page.get("status") == "completed"),
            "evidence_item_count": len(items),
            "clause_link_count": len(clause_links),
            "evidence_type_counts": dict(evidence_type_counts),
            "source_layer_counts": dict(source_layer_counts),
            "skipped_reason_counts": dict(skipped_reason_counts),
            "frontier_url_count": (crawl or {}).get("frontier_url_count", 0),
            "mapped_clause_count": len({link["clause_id"] for link in clause_links}),
            "evidence_note": (
                "Evidence graph normalizes crawler, static HTML, rendered browser and scanner evidence. "
                "Future AI agents should cite evidence_ids from this graph instead of reasoning from raw pages."
            ),
        },
    }
