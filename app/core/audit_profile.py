from __future__ import annotations

import os
from dataclasses import dataclass, replace

from app.core.enums import AuditMode
from app.crawler.rendered_evidence import RenderConfig
from app.crawler.site_crawler import CrawlConfig
from app.documents.fetcher import DocumentFetchConfig
from app.security.tls import PassiveSecurityConfig


DEFAULT_AUDIT_PROFILE_ID = "complete"


def _positive_int_env(name: str, default: int) -> int:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer.") from error
    if value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _non_negative_int_env(name: str, default: int) -> int:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be zero or a positive integer.") from error
    if value < 0:
        raise ValueError(f"{name} must be zero or a positive integer.")
    return value


def _positive_float_env(name: str, default: float) -> float:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    try:
        value = float(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive number.") from error
    if value <= 0:
        raise ValueError(f"{name} must be a positive number.")
    return value


def _non_negative_float_env(name: str, default: float) -> float:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    try:
        value = float(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be zero or a positive number.") from error
    if value < 0:
        raise ValueError(f"{name} must be zero or a positive number.")
    return value


@dataclass(frozen=True)
class AuditProfile:
    profile_id: str
    label: str
    purpose: str
    crawl_max_pages: int
    crawl_max_depth: int
    crawl_max_seconds: float
    crawl_max_sitemap_urls: int
    crawl_max_discovered_urls: int
    crawl_request_delay_seconds: float
    render_max_pages: int
    render_timeout_ms: int
    render_max_total_seconds: float
    render_browser_engines: tuple[str, ...]
    render_cross_browser_pages: int
    document_max_documents: int
    document_timeout_seconds: float
    document_max_total_seconds: float
    document_max_bytes: int
    link_check_max_links: int
    link_check_timeout_seconds: float
    link_check_max_total_seconds: float
    tls_timeout_seconds: float = 10.0
    persist_html_snapshots: bool = True
    capture_screenshots: bool = True

    def __post_init__(self) -> None:
        if self.crawl_max_pages < 1:
            raise ValueError("crawl_max_pages must be at least 1.")
        if self.crawl_max_depth < 0:
            raise ValueError("crawl_max_depth must be zero or greater.")
        if self.crawl_max_seconds <= 0:
            raise ValueError("crawl_max_seconds must be greater than zero.")
        if self.crawl_max_sitemap_urls < 0:
            raise ValueError("crawl_max_sitemap_urls must be zero or greater.")
        if self.crawl_max_discovered_urls < self.crawl_max_pages:
            raise ValueError("crawl_max_discovered_urls must be greater than or equal to crawl_max_pages.")
        if self.crawl_request_delay_seconds < 0:
            raise ValueError("crawl_request_delay_seconds must be zero or greater.")
        if self.render_max_pages < 1:
            raise ValueError("render_max_pages must be at least 1.")
        if self.render_timeout_ms <= 0:
            raise ValueError("render_timeout_ms must be greater than zero.")
        if self.render_max_total_seconds <= 0:
            raise ValueError("render_max_total_seconds must be greater than zero.")
        if not self.render_browser_engines:
            raise ValueError("render_browser_engines must contain at least one browser engine.")
        if any(engine not in {"chromium", "firefox", "webkit"} for engine in self.render_browser_engines):
            raise ValueError("render_browser_engines may contain only chromium, firefox, and webkit.")
        if len(set(self.render_browser_engines)) != len(self.render_browser_engines):
            raise ValueError("render_browser_engines must not contain duplicates.")
        if self.render_cross_browser_pages < 0:
            raise ValueError("render_cross_browser_pages must be zero or greater.")
        if self.document_max_documents < 0:
            raise ValueError("document_max_documents must be zero or greater.")
        if self.document_timeout_seconds <= 0:
            raise ValueError("document_timeout_seconds must be greater than zero.")
        if self.document_max_total_seconds <= 0:
            raise ValueError("document_max_total_seconds must be greater than zero.")
        if self.document_max_bytes < 1024:
            raise ValueError("document_max_bytes must be at least 1024 bytes.")
        if self.link_check_max_links < 1:
            raise ValueError("link_check_max_links must be at least 1.")
        if self.link_check_timeout_seconds <= 0:
            raise ValueError("link_check_timeout_seconds must be greater than zero.")
        if self.link_check_max_total_seconds <= 0:
            raise ValueError("link_check_max_total_seconds must be greater than zero.")
        if self.tls_timeout_seconds <= 0:
            raise ValueError("tls_timeout_seconds must be greater than zero.")

    def crawl_config(self, audit_mode: AuditMode) -> CrawlConfig:
        return CrawlConfig(
            audit_mode=audit_mode,
            max_pages=self.crawl_max_pages,
            max_depth=self.crawl_max_depth,
            max_crawl_seconds=self.crawl_max_seconds,
            max_sitemap_urls=self.crawl_max_sitemap_urls,
            max_discovered_urls=self.crawl_max_discovered_urls,
            request_delay_seconds=self.crawl_request_delay_seconds,
            store_html=self.persist_html_snapshots,
        )

    def render_config(self, audit_mode: AuditMode) -> RenderConfig:
        return RenderConfig(
            audit_mode=audit_mode,
            max_pages=self.render_max_pages,
            timeout_ms=self.render_timeout_ms,
            browser_engine=self.render_browser_engines[0],
            capture_screenshot=self.capture_screenshots,
        )

    def document_fetch_config(self, audit_mode: AuditMode) -> DocumentFetchConfig:
        return DocumentFetchConfig(
            audit_mode=audit_mode,
            max_documents=self.document_max_documents,
            timeout_seconds=self.document_timeout_seconds,
            max_total_seconds=self.document_max_total_seconds,
            max_document_bytes=self.document_max_bytes,
        )

    def security_config(self, audit_mode: AuditMode) -> PassiveSecurityConfig:
        return PassiveSecurityConfig(
            audit_mode=audit_mode,
            timeout_seconds=self.tls_timeout_seconds,
        )

    def to_dict(self) -> dict:
        return {
            "profile_id": self.profile_id,
            "label": self.label,
            "purpose": self.purpose,
            "crawl_max_pages": self.crawl_max_pages,
            "crawl_max_depth": self.crawl_max_depth,
            "crawl_max_seconds": self.crawl_max_seconds,
            "crawl_max_sitemap_urls": self.crawl_max_sitemap_urls,
            "crawl_max_discovered_urls": self.crawl_max_discovered_urls,
            "crawl_request_delay_seconds": self.crawl_request_delay_seconds,
            "render_max_pages": self.render_max_pages,
            "render_timeout_ms": self.render_timeout_ms,
            "render_max_total_seconds": self.render_max_total_seconds,
            "render_browser_engines": list(self.render_browser_engines),
            "render_cross_browser_pages": self.render_cross_browser_pages,
            "document_max_documents": self.document_max_documents,
            "document_timeout_seconds": self.document_timeout_seconds,
            "document_max_total_seconds": self.document_max_total_seconds,
            "document_max_bytes": self.document_max_bytes,
            "link_check_max_links": self.link_check_max_links,
            "link_check_timeout_seconds": self.link_check_timeout_seconds,
            "link_check_max_total_seconds": self.link_check_max_total_seconds,
            "tls_timeout_seconds": self.tls_timeout_seconds,
            "persist_html_snapshots": self.persist_html_snapshots,
            "capture_screenshots": self.capture_screenshots,
        }


COMPLETE_AUDIT_PROFILE = AuditProfile(
    profile_id=DEFAULT_AUDIT_PROFILE_ID,
    label="Complete GIGW audit",
    purpose=(
        "Single audit evidence configuration. Collects multi-page crawl evidence, "
        "HTML snapshots, rendered screenshots, document artifacts and passive TLS evidence."
    ),
    crawl_max_pages=100,
    crawl_max_depth=3,
    crawl_max_seconds=600.0,
    crawl_max_sitemap_urls=200,
    crawl_max_discovered_urls=2000,
    crawl_request_delay_seconds=0.25,
    render_max_pages=25,
    render_timeout_ms=12_000,
    render_max_total_seconds=180.0,
    render_browser_engines=("chromium", "firefox", "webkit"),
    render_cross_browser_pages=5,
    document_max_documents=25,
    document_timeout_seconds=30.0,
    document_max_total_seconds=180.0,
    document_max_bytes=10 * 1024 * 1024,
    link_check_max_links=500,
    link_check_timeout_seconds=10.0,
    link_check_max_total_seconds=120.0,
    tls_timeout_seconds=10.0,
)


def _profile_with_environment_overrides(profile: AuditProfile) -> AuditProfile:
    """Apply deployment-time limits while keeping one complete-audit mode."""

    crawl_max_pages = _positive_int_env(
        "GIGW_AUDITOR_CRAWL_MAX_PAGES",
        profile.crawl_max_pages,
    )
    crawl_max_discovered_urls = _positive_int_env(
        "GIGW_AUDITOR_CRAWL_MAX_DISCOVERED_URLS",
        profile.crawl_max_discovered_urls,
    )
    crawl_max_discovered_urls = max(crawl_max_discovered_urls, crawl_max_pages)
    return replace(
        profile,
        crawl_max_pages=crawl_max_pages,
        crawl_max_depth=_non_negative_int_env(
            "GIGW_AUDITOR_CRAWL_MAX_DEPTH",
            profile.crawl_max_depth,
        ),
        crawl_max_seconds=_positive_float_env(
            "GIGW_AUDITOR_CRAWL_MAX_SECONDS",
            profile.crawl_max_seconds,
        ),
        crawl_max_sitemap_urls=_non_negative_int_env(
            "GIGW_AUDITOR_CRAWL_MAX_SITEMAP_URLS",
            profile.crawl_max_sitemap_urls,
        ),
        crawl_max_discovered_urls=crawl_max_discovered_urls,
        crawl_request_delay_seconds=_non_negative_float_env(
            "GIGW_AUDITOR_CRAWL_REQUEST_DELAY_SECONDS",
            profile.crawl_request_delay_seconds,
        ),
        render_max_pages=_positive_int_env(
            "GIGW_AUDITOR_RENDER_MAX_PAGES",
            profile.render_max_pages,
        ),
        render_timeout_ms=_positive_int_env(
            "GIGW_AUDITOR_RENDER_TIMEOUT_MS",
            profile.render_timeout_ms,
        ),
        render_max_total_seconds=_positive_float_env(
            "GIGW_AUDITOR_RENDER_MAX_TOTAL_SECONDS",
            profile.render_max_total_seconds,
        ),
        render_cross_browser_pages=_non_negative_int_env(
            "GIGW_AUDITOR_RENDER_CROSS_BROWSER_PAGES",
            profile.render_cross_browser_pages,
        ),
        document_max_documents=_non_negative_int_env(
            "GIGW_AUDITOR_DOCUMENT_MAX_DOCUMENTS",
            profile.document_max_documents,
        ),
        link_check_max_links=_positive_int_env(
            "GIGW_AUDITOR_LINK_CHECK_MAX_LINKS",
            profile.link_check_max_links,
        ),
    )


def get_audit_profile(profile_id: str = DEFAULT_AUDIT_PROFILE_ID) -> AuditProfile:
    if profile_id != DEFAULT_AUDIT_PROFILE_ID:
        raise ValueError("Only the complete audit profile is supported.")
    return _profile_with_environment_overrides(COMPLETE_AUDIT_PROFILE)
