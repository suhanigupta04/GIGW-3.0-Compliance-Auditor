from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from heapq import heappop, heappush
from time import monotonic, sleep
from typing import Callable
from urllib import robotparser
from urllib.parse import parse_qsl, urlencode, urldefrag, urljoin, urlsplit, urlunsplit

import httpx

from app.core.config import DEFAULT_CRAWLER_USER_AGENT, get_settings
from app.core.enums import AuditMode
from app.crawler.document_inventory import (
    build_document_record,
    build_document_records_from_links,
    merge_document_inventories,
    normalize_document_url,
    group_duplicate_documents,
)
from app.crawler.evidence_extractor import extract_html_signals
from app.crawler.fetch_page import MAX_REDIRECTS, MAX_RESPONSE_BYTES
from app.crawler.page_fingerprint import fingerprint_page
from app.crawler.page_classifier import classify_page
from app.crawler.url_policy import DnsResolver, evaluate_dns_policy, evaluate_url_policy, resolve_hostname_addresses


BROWSER_COMPATIBLE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)
DEFAULT_USER_AGENT = BROWSER_COMPATIBLE_USER_AGENT
CRAWLER_USER_AGENT = DEFAULT_CRAWLER_USER_AGENT
DEFAULT_ACCEPT_HEADER = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
DEFAULT_IGNORED_QUERY_PARAMS = (
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "msclkid",
    "sessionid",
    "phpsessid",
    "jsessionid",
)
IMPORTANT_PATH_TERMS = (
    "about",
    "contact",
    "feedback",
    "sitemap",
    "site-map",
    "accessibility",
    "privacy",
    "terms",
    "help",
    "grievance",
    "search",
    "hindi",
)
SKIPPED_SCHEMES = ("mailto:", "tel:", "javascript:", "data:", "#")
ProgressCallback = Callable[[str, dict], None]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class CrawlConfig:
    audit_mode: AuditMode = AuditMode.READINESS
    max_pages: int = 25
    max_depth: int = 2
    timeout_seconds: float = 30.0
    max_crawl_seconds: float = 180.0
    max_response_bytes: int = MAX_RESPONSE_BYTES
    respect_robots: bool = True
    include_sitemap: bool = True
    same_host_only: bool = True
    max_links_per_page: int = 200
    max_sitemap_urls: int = 50
    max_sitemap_files: int = 50
    max_discovered_urls: int = 500
    max_query_variants_per_path: int = 5
    request_delay_seconds: float = 0.2
    max_retries: int = 2
    retry_backoff_seconds: float = 0.5
    max_retry_after_seconds: float = 30.0
    retry_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)
    store_html: bool = False
    validate_public_dns: bool = True
    initial_request_profile: str = "crawler"
    retry_with_browser_profile_on_forbidden: bool = True
    checkpoint_interval_pages: int = 5
    dns_resolver: DnsResolver = resolve_hostname_addresses
    ignored_query_params: tuple[str, ...] = DEFAULT_IGNORED_QUERY_PARAMS
    user_agent: str = field(default_factory=lambda: get_settings().crawler_user_agent)

    def __post_init__(self) -> None:
        if self.max_pages < 1:
            raise ValueError("max_pages must be at least 1.")
        if self.max_depth < 0:
            raise ValueError("max_depth must be zero or greater.")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if self.max_crawl_seconds <= 0:
            raise ValueError("max_crawl_seconds must be greater than zero.")
        if self.max_response_bytes < 1024:
            raise ValueError("max_response_bytes must be at least 1024 bytes.")
        if self.max_links_per_page < 1:
            raise ValueError("max_links_per_page must be at least 1.")
        if self.max_sitemap_urls < 0:
            raise ValueError("max_sitemap_urls must be zero or greater.")
        if self.max_sitemap_files < 1:
            raise ValueError("max_sitemap_files must be at least 1.")
        if self.max_discovered_urls < self.max_pages:
            raise ValueError("max_discovered_urls must be greater than or equal to max_pages.")
        if self.max_query_variants_per_path < 1:
            raise ValueError("max_query_variants_per_path must be at least 1.")
        if self.request_delay_seconds < 0:
            raise ValueError("request_delay_seconds must be zero or greater.")
        if self.max_retries < 0:
            raise ValueError("max_retries must be zero or greater.")
        if self.retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be zero or greater.")
        if self.max_retry_after_seconds < 0:
            raise ValueError("max_retry_after_seconds must be zero or greater.")
        if self.initial_request_profile not in {"browser_compatible", "crawler"}:
            raise ValueError("initial_request_profile must be 'browser_compatible' or 'crawler'.")
        if self.checkpoint_interval_pages < 1:
            raise ValueError("checkpoint_interval_pages must be at least 1.")


@dataclass(frozen=True)
class CrawlCandidate:
    url: str
    depth: int
    source: str
    parent_url: str | None = None

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "depth": self.depth,
            "source": self.source,
            "parent_url": self.parent_url,
        }


class CrawlFrontier:
    """Deterministic relevance-aware crawl frontier with a serializable state."""

    def __init__(self, candidates: list[CrawlCandidate] | None = None) -> None:
        self._heap: list[tuple[tuple, int, CrawlCandidate]] = []
        self._sequence = 0
        for candidate in candidates or []:
            self.append(candidate)

    def append(self, candidate: CrawlCandidate) -> None:
        heappush(self._heap, (_candidate_priority(candidate), self._sequence, candidate))
        self._sequence += 1

    def popleft(self) -> CrawlCandidate:
        return heappop(self._heap)[2]

    def snapshot(self) -> list[dict]:
        return [
            candidate.to_dict()
            for _priority_value, _sequence, candidate in sorted(self._heap)
        ]

    def __bool__(self) -> bool:
        return bool(self._heap)

    def __len__(self) -> int:
        return len(self._heap)


@dataclass
class SkippedUrl:
    url: str
    reason: str
    source: str
    depth: int
    parent_url: str | None = None
    reason_code: str | None = None

    def __post_init__(self) -> None:
        if self.reason_code:
            return
        reason = self.reason.lower()
        if "robots.txt" in reason:
            self.reason_code = "robots_excluded"
        elif "same-host" in reason or "host scope" in reason:
            self.reason_code = "off_domain"
        elif "query variant" in reason:
            self.reason_code = "query_variant_limit"
        elif "discovered url limit" in reason:
            self.reason_code = "discovered_url_limit"
        elif "per-page link discovery limit" in reason:
            self.reason_code = "max_links_per_page"
        elif "maximum crawl depth" in reason:
            self.reason_code = "depth_limit"
        elif "already visited" in reason:
            self.reason_code = "already_visited"
        elif "already queued" in reason:
            self.reason_code = "already_queued"
        elif "unsupported" in reason or "policy" in reason:
            self.reason_code = "url_policy_blocked"
        else:
            self.reason_code = "other"

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "reason": self.reason,
            "source": self.source,
            "depth": self.depth,
            "parent_url": self.parent_url,
            "reason_code": self.reason_code,
        }

    @classmethod
    def from_dict(cls, value: dict) -> SkippedUrl:
        return cls(
            url=str(value.get("url") or ""),
            reason=str(value.get("reason") or "Unknown skip reason."),
            source=str(value.get("source") or "unknown"),
            depth=int(value.get("depth") or 0),
            parent_url=value.get("parent_url"),
            reason_code=value.get("reason_code"),
        )


@dataclass
class CrawledPage:
    requested_url: str
    final_url: str
    depth: int
    source: str
    parent_url: str | None = None
    status: str = "completed"
    http_status_code: int | None = None
    content_type: str | None = None
    response_bytes: int = 0
    response_time_ms: float | None = None
    fetched_at: str = field(default_factory=_now_iso)
    error: str | None = None
    headers: dict[str, str] = field(default_factory=dict)
    signals: dict = field(default_factory=dict)
    redirect_chain: list[str] = field(default_factory=list)
    request_profile: str = "crawler"
    fetch_attempts: list[dict] = field(default_factory=list)
    html: str | None = None

    def to_dict(self) -> dict:
        return {
            "requested_url": self.requested_url,
            "final_url": self.final_url,
            "depth": self.depth,
            "source": self.source,
            "parent_url": self.parent_url,
            "status": self.status,
            "http_status_code": self.http_status_code,
            "content_type": self.content_type,
            "response_bytes": self.response_bytes,
            "response_time_ms": self.response_time_ms,
            "fetched_at": self.fetched_at,
            "error": self.error,
            "headers": self.headers,
            "signals": self.signals,
            "redirect_chain": self.redirect_chain,
            "redirect_hop_count": len(self.redirect_chain),
            "redirected_http_to_https": (
                urlsplit(self.requested_url).scheme.lower() == "http"
                and urlsplit(self.final_url).scheme.lower() == "https"
            ),
            "request_profile": self.request_profile,
            "fetch_attempts": self.fetch_attempts,
            "html": self.html,
        }

    @classmethod
    def from_dict(cls, value: dict) -> CrawledPage:
        return cls(
            requested_url=str(value.get("requested_url") or value.get("final_url") or ""),
            final_url=str(value.get("final_url") or value.get("requested_url") or ""),
            depth=int(value.get("depth") or 0),
            source=str(value.get("source") or "unknown"),
            parent_url=value.get("parent_url"),
            status=str(value.get("status") or "completed"),
            http_status_code=value.get("http_status_code"),
            content_type=value.get("content_type"),
            response_bytes=int(value.get("response_bytes") or 0),
            response_time_ms=value.get("response_time_ms"),
            fetched_at=str(value.get("fetched_at") or _now_iso()),
            error=value.get("error"),
            headers=dict(value.get("headers") or {}),
            signals=dict(value.get("signals") or {}),
            redirect_chain=list(value.get("redirect_chain") or []),
            request_profile=str(value.get("request_profile") or "crawler"),
            fetch_attempts=list(value.get("fetch_attempts") or []),
            html=value.get("html"),
        )


@dataclass
class CrawlResult:
    requested_url: str
    audit_mode: str
    status: str
    started_at: str
    completed_at: str
    seed_policy: dict
    config: dict = field(default_factory=dict)
    dns_policy: dict = field(default_factory=dict)
    pages: list[CrawledPage] = field(default_factory=list)
    skipped_urls: list[SkippedUrl] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    robots: dict = field(default_factory=dict)
    sitemap_urls: list[str] = field(default_factory=list)
    sitemap_manifest: dict = field(default_factory=dict)
    discovered_url_count: int = 0
    stop_reason: str = "unknown"
    frontier_url_count: int = 0
    frontier_urls: list[dict] = field(default_factory=list)
    limits_reached: list[str] = field(default_factory=list)
    crawl_duration_seconds: float | None = None

    def completed_pages(self) -> list[CrawledPage]:
        return [page for page in self.pages if page.status == "completed"]

    def to_dict(self) -> dict:
        return {
            "requested_url": self.requested_url,
            "audit_mode": self.audit_mode,
            "status": self.status,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "seed_policy": self.seed_policy,
            "config": self.config,
            "dns_policy": self.dns_policy,
            "pages": [page.to_dict() for page in self.pages],
            "skipped_urls": [item.to_dict() for item in self.skipped_urls],
            "errors": self.errors,
            "robots": self.robots,
            "sitemap_urls": self.sitemap_urls,
            "sitemap_manifest": self.sitemap_manifest,
            "discovered_url_count": self.discovered_url_count,
            "stop_reason": self.stop_reason,
            "frontier_url_count": self.frontier_url_count,
            "frontier_urls": self.frontier_urls,
            "limits_reached": self.limits_reached,
            "crawl_duration_seconds": self.crawl_duration_seconds,
            "page_status_counts": {
                status: sum(1 for page in self.pages if page.status == status)
                for status in sorted({page.status for page in self.pages})
            },
        }

    @classmethod
    def from_dict(cls, value: dict) -> CrawlResult:
        return cls(
            requested_url=str(value.get("requested_url") or ""),
            audit_mode=str(value.get("audit_mode") or AuditMode.READINESS.value),
            status=str(value.get("status") or "partial"),
            started_at=str(value.get("started_at") or _now_iso()),
            completed_at=str(value.get("completed_at") or _now_iso()),
            seed_policy=dict(value.get("seed_policy") or {}),
            config=dict(value.get("config") or {}),
            dns_policy=dict(value.get("dns_policy") or {}),
            pages=[
                CrawledPage.from_dict(page)
                for page in (value.get("pages") or [])
                if isinstance(page, dict)
            ],
            skipped_urls=[
                SkippedUrl.from_dict(skipped)
                for skipped in (value.get("skipped_urls") or [])
                if isinstance(skipped, dict)
            ],
            errors=[str(error) for error in (value.get("errors") or [])],
            robots=dict(value.get("robots") or {}),
            sitemap_urls=[str(url) for url in (value.get("sitemap_urls") or [])],
            sitemap_manifest=dict(value.get("sitemap_manifest") or {}),
            discovered_url_count=int(value.get("discovered_url_count") or 0),
            stop_reason=str(value.get("stop_reason") or "unknown"),
            frontier_url_count=int(value.get("frontier_url_count") or 0),
            frontier_urls=[
                dict(candidate)
                for candidate in (value.get("frontier_urls") or [])
                if isinstance(candidate, dict)
            ],
            limits_reached=[str(limit) for limit in (value.get("limits_reached") or [])],
            crawl_duration_seconds=value.get("crawl_duration_seconds"),
        )


class ResponseTooLarge(ValueError):
    pass


def _skip_affects_crawl_completeness(skipped_url: SkippedUrl) -> bool:
    return skipped_url.reason_code not in {
        "off_domain",
        "already_visited",
        "already_queued",
    }


def _config_summary(config: CrawlConfig) -> dict:
    return {
        "max_pages": config.max_pages,
        "max_depth": config.max_depth,
        "timeout_seconds": config.timeout_seconds,
        "max_crawl_seconds": config.max_crawl_seconds,
        "max_response_bytes": config.max_response_bytes,
        "respect_robots": config.respect_robots,
        "include_sitemap": config.include_sitemap,
        "same_host_only": config.same_host_only,
        "max_links_per_page": config.max_links_per_page,
        "max_sitemap_urls": config.max_sitemap_urls,
        "max_sitemap_files": config.max_sitemap_files,
        "max_discovered_urls": config.max_discovered_urls,
        "max_query_variants_per_path": config.max_query_variants_per_path,
        "request_delay_seconds": config.request_delay_seconds,
        "max_retries": config.max_retries,
        "retry_backoff_seconds": config.retry_backoff_seconds,
        "max_retry_after_seconds": config.max_retry_after_seconds,
        "retry_status_codes": list(config.retry_status_codes),
        "store_html": config.store_html,
        "validate_public_dns": config.validate_public_dns,
        "initial_request_profile": config.initial_request_profile,
        "retry_with_browser_profile_on_forbidden": config.retry_with_browser_profile_on_forbidden,
        "checkpoint_interval_pages": config.checkpoint_interval_pages,
        "user_agent": config.user_agent,
        "ignored_query_params": list(config.ignored_query_params),
    }


def _elapsed_seconds(started_monotonic: float) -> float:
    return round(monotonic() - started_monotonic, 3)


def _emit_progress(progress_callback: ProgressCallback | None, event_type: str, metadata: dict) -> None:
    if not progress_callback:
        return
    try:
        progress_callback(event_type, metadata)
    except Exception:
        # Progress reporting is operational telemetry; it should never fail the crawl itself.
        return


def _live_crawl_checkpoint(
    *,
    requested_url: str,
    config: CrawlConfig,
    started_at: str,
    seed_policy: dict,
    dns_policy: dict,
    pages: list[CrawledPage],
    skipped_urls: list[SkippedUrl],
    errors: list[str],
    robots: dict,
    sitemap_urls: list[str],
    sitemap_manifest: dict,
    discovered_count: int,
    queue: CrawlFrontier,
    visited_urls: set[str],
    limits_reached: list[str],
    started_monotonic: float,
) -> dict:
    checkpoint = CrawlResult(
        requested_url=requested_url,
        audit_mode=config.audit_mode.value,
        status="running",
        started_at=started_at,
        completed_at=_now_iso(),
        seed_policy=seed_policy,
        config=_config_summary(config),
        dns_policy=dns_policy,
        pages=pages,
        skipped_urls=skipped_urls,
        errors=errors,
        robots=robots,
        sitemap_urls=sitemap_urls,
        sitemap_manifest=sitemap_manifest,
        discovered_url_count=discovered_count,
        stop_reason="crawl_in_progress",
        frontier_url_count=len(queue),
        frontier_urls=queue.snapshot(),
        limits_reached=sorted(set(limits_reached)),
        crawl_duration_seconds=_elapsed_seconds(started_monotonic),
    ).to_dict()
    checkpoint["visited_urls"] = sorted(visited_urls)
    for page in checkpoint["pages"]:
        page["html"] = None
    return checkpoint


def _host_aliases(hostname: str | None) -> set[str]:
    if not hostname:
        return set()
    hostname = hostname.lower()
    aliases = {hostname}
    if hostname.startswith("www."):
        aliases.add(hostname[4:])
    else:
        aliases.add(f"www.{hostname}")
    return aliases


def _normalize_query(query: str, ignored_query_params: tuple[str, ...]) -> str:
    ignored = {param.lower() for param in ignored_query_params}
    kept_pairs = [
        (key, value)
        for key, value in parse_qsl(query, keep_blank_values=True)
        if key.lower() not in ignored
    ]
    return urlencode(sorted(kept_pairs), doseq=True)


def _normalize_url(
    url: str,
    base_url: str | None = None,
    ignored_query_params: tuple[str, ...] = DEFAULT_IGNORED_QUERY_PARAMS,
) -> str | None:
    candidate = (url or "").strip()
    if not candidate:
        return None
    if candidate.lower().startswith(SKIPPED_SCHEMES):
        return None
    absolute_url = urljoin(base_url, candidate) if base_url else candidate
    absolute_url, _fragment = urldefrag(absolute_url)
    parsed = urlsplit(absolute_url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"{hostname}{port}"
    path = parsed.path or "/"
    query = _normalize_query(parsed.query, ignored_query_params)
    return urlunsplit((scheme, netloc, path, query, ""))


def _same_allowed_host(url: str, allowed_hosts: set[str]) -> bool:
    hostname = (urlsplit(url).hostname or "").lower()
    return hostname in allowed_hosts


def _priority(url: str) -> tuple[int, int, str]:
    parsed = urlsplit(url)
    haystack = f"{parsed.path} {parsed.query}".lower()
    for index, term in enumerate(IMPORTANT_PATH_TERMS):
        if term in haystack:
            return (0, index, url)
    return (1, len(parsed.path), url)


def _candidate_priority(candidate: CrawlCandidate) -> tuple:
    source_priority = {
        "seed": 0,
        "language_link": 1,
        "sitemap": 2,
        "rendered_link": 3,
        "resume": 3,
        "link": 4,
    }.get(candidate.source, 5)
    path_priority = _priority(candidate.url)
    return (source_priority, path_priority[0], candidate.depth, path_priority[1], path_priority[2])


def _query_variant_key(url: str) -> tuple[str, str, str]:
    parsed = urlsplit(url)
    return (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/")


def _maybe_wait(config: CrawlConfig) -> None:
    if config.request_delay_seconds > 0:
        sleep(config.request_delay_seconds)


def _retry_wait(config: CrawlConfig, retry_index: int, response: httpx.Response | None = None) -> float:
    retry_after = (response.headers.get("retry-after") if response is not None else None) or ""
    try:
        retry_after_seconds = float(retry_after)
    except ValueError:
        retry_after_seconds = 0.0
    delay_seconds = (
        min(retry_after_seconds, config.max_retry_after_seconds)
        if retry_after_seconds > 0
        else config.retry_backoff_seconds * (2 ** retry_index)
    )
    if delay_seconds > 0:
        sleep(delay_seconds)
    return delay_seconds


def _request_headers(config: CrawlConfig, profile: str) -> dict[str, str]:
    if profile == "browser_compatible":
        return {
            "User-Agent": BROWSER_COMPATIBLE_USER_AGENT,
            "Accept": DEFAULT_ACCEPT_HEADER,
            "Accept-Encoding": "identity",
            "Accept-Language": "en-US,en;q=0.9,hi;q=0.8",
            "Cache-Control": "no-cache",
            "Upgrade-Insecure-Requests": "1",
        }
    return {
        "User-Agent": config.user_agent,
        "Accept": DEFAULT_ACCEPT_HEADER,
        "Accept-Encoding": "identity",
        "Accept-Language": "en-US,en;q=0.9,hi;q=0.8",
    }


def _limited_get(client: httpx.Client, url: str, config: CrawlConfig, profile: str) -> httpx.Response:
    _maybe_wait(config)
    request = client.build_request("GET", url, headers=_request_headers(config, profile))
    response = client.send(request, stream=True)
    chunks: list[bytes] = []
    total_bytes = 0
    try:
        for chunk in response.iter_bytes():
            total_bytes += len(chunk)
            if total_bytes > config.max_response_bytes:
                raise ResponseTooLarge("The response exceeded the configured crawler byte limit.")
            chunks.append(chunk)
        return httpx.Response(
            status_code=response.status_code,
            headers=response.headers,
            content=b"".join(chunks),
            request=response.request,
            extensions=response.extensions,
        )
    finally:
        response.close()


def _decompression_error_page(candidate: CrawlCandidate, config: CrawlConfig, error: Exception) -> CrawledPage:
    return CrawledPage(
        requested_url=candidate.url,
        final_url=candidate.url,
        depth=candidate.depth,
        source=candidate.source,
        parent_url=candidate.parent_url,
        status="decode_error",
        error=(
            "The target server returned a response that could not be decoded. "
            "The crawler requests uncompressed content, but the server may be sending "
            f"an invalid compressed payload: {error}"
        ),
        request_profile=(
            "browser_compatible"
            if config.initial_request_profile == "browser_compatible"
            else "crawler"
        ),
        fetch_attempts=[
            {
                "url": candidate.url,
                "request_profile": (
                    "browser_compatible"
                    if config.initial_request_profile == "browser_compatible"
                    else "crawler"
                ),
                "error": str(error),
                "reason": "Response decompression failed.",
            }
        ],
    )


def _is_socket_permission_error(error: BaseException) -> bool:
    if getattr(error, "winerror", None) == 10013:
        return True
    message = str(error).casefold()
    return "winerror 10013" in message or "forbidden by its access permissions" in message


def _socket_permission_error_page(candidate: CrawlCandidate, error: Exception) -> CrawledPage:
    return CrawledPage(
        requested_url=candidate.url,
        final_url=candidate.url,
        depth=candidate.depth,
        source=candidate.source,
        parent_url=candidate.parent_url,
        status="network_blocked",
        error=(
            "The local operating system, firewall, antivirus, proxy, or execution sandbox blocked "
            f"the crawler from opening an outbound network socket: {error}"
        ),
        fetch_attempts=[
            {
                "url": candidate.url,
                "request_profile": "crawler",
                "error": str(error),
                "reason": "Outbound socket permission denied by the local environment.",
            }
        ],
    )


def _fetch_with_redirect_checks(
    client: httpx.Client,
    url: str,
    config: CrawlConfig,
    allowed_hosts: set[str],
) -> tuple[httpx.Response, list[str], list[dict]]:
    current_url = url
    redirect_chain: list[str] = []
    fetch_attempts: list[dict] = []
    for _ in range(MAX_REDIRECTS + 1):
        policy = evaluate_url_policy(current_url, config.audit_mode)
        if not policy.fetch_allowed:
            raise ValueError(policy.reason)
        if config.same_host_only and allowed_hosts and not _same_allowed_host(current_url, allowed_hosts):
            raise ValueError("Redirect or URL moved outside the allowed host scope.")
        if config.validate_public_dns:
            dns_policy = evaluate_dns_policy(urlsplit(current_url).hostname, config.audit_mode, config.dns_resolver)
            if not dns_policy.fetch_allowed:
                raise ValueError(f"DNS safety check failed: {dns_policy.reason}")

        response: httpx.Response | None = None
        for retry_index in range(config.max_retries + 1):
            initial_profile = (
                "browser_compatible"
                if config.initial_request_profile == "browser_compatible"
                else "crawler"
            )
            active_profile = initial_profile
            try:
                response = _limited_get(client, current_url, config, initial_profile)
                if (
                    response.status_code == 403
                    and active_profile != "browser_compatible"
                    and config.retry_with_browser_profile_on_forbidden
                ):
                    fetch_attempts.append(
                        {
                            "url": current_url,
                            "request_profile": "crawler",
                            "http_status_code": response.status_code,
                            "attempt": retry_index + 1,
                            "reason": "Forbidden response triggered browser-compatible retry.",
                        }
                    )
                    response = _limited_get(client, current_url, config, "browser_compatible")
                    active_profile = "browser_compatible"
            except (
                httpx.TimeoutException,
                httpx.ConnectError,
                httpx.ReadError,
                httpx.RemoteProtocolError,
                httpx.NetworkError,
            ) as error:
                will_retry = retry_index < config.max_retries
                fetch_attempts.append(
                    {
                        "url": current_url,
                        "request_profile": active_profile,
                        "attempt": retry_index + 1,
                        "error": str(error),
                        "will_retry": will_retry,
                    }
                )
                if will_retry:
                    delay_seconds = _retry_wait(config, retry_index)
                    fetch_attempts[-1]["retry_delay_seconds"] = delay_seconds
                    continue
                raise

            fetch_attempts.append(
                {
                    "url": current_url,
                    "request_profile": active_profile,
                    "http_status_code": response.status_code,
                    "attempt": retry_index + 1,
                    "will_retry": (
                        response.status_code in config.retry_status_codes
                        and retry_index < config.max_retries
                    ),
                }
            )
            if response.status_code in config.retry_status_codes and retry_index < config.max_retries:
                delay_seconds = _retry_wait(config, retry_index, response)
                fetch_attempts[-1]["retry_delay_seconds"] = delay_seconds
                continue
            break

        if response is None:
            raise ValueError("The website did not return a response.")
        if 300 <= response.status_code < 400:
            location = response.headers.get("location")
            if not location:
                raise ValueError("The website returned a redirect without a destination.")
            next_url = _normalize_url(location, current_url, config.ignored_query_params)
            if not next_url:
                raise ValueError("The website redirected to an unsupported URL.")
            redirect_policy = evaluate_url_policy(next_url, config.audit_mode)
            if not redirect_policy.fetch_allowed:
                raise ValueError(f"Unsafe redirect blocked: {redirect_policy.reason}")
            redirect_chain.append(next_url)
            current_url = next_url
            continue
        return response, redirect_chain, fetch_attempts
    raise ValueError("The website exceeded the maximum redirect limit.")


def _robots_url(seed_url: str) -> str:
    parsed = urlsplit(seed_url)
    return urlunsplit((parsed.scheme, parsed.netloc, "/robots.txt", "", ""))


def _sitemap_url(seed_url: str) -> str:
    parsed = urlsplit(seed_url)
    return urlunsplit((parsed.scheme, parsed.netloc, "/sitemap.xml", "", ""))


def _load_robots(
    client: httpx.Client,
    seed_url: str,
    config: CrawlConfig,
    allowed_hosts: set[str],
) -> tuple[robotparser.RobotFileParser | None, dict, list[str]]:
    robots_url = _robots_url(seed_url)
    robots_info = {"url": robots_url, "status": "not_checked", "sitemaps": []}
    if not config.respect_robots:
        robots_info["status"] = "disabled"
        return None, robots_info, []

    try:
        response, redirects, attempts = _fetch_with_redirect_checks(client, robots_url, config, allowed_hosts)
    except Exception as error:  # noqa: BLE001 - crawler records and continues on auxiliary fetch failures.
        robots_info.update({"status": "unavailable", "error": str(error)})
        return None, robots_info, []

    robots_info.update(
        {
            "http_status_code": response.status_code,
            "final_url": str(response.url),
            "redirect_chain": redirects,
            "fetch_attempts": attempts,
        }
    )
    if response.status_code >= 400:
        robots_info["status"] = "not_found"
        return None, robots_info, []

    parser = robotparser.RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.text.splitlines())
    sitemaps = parser.site_maps() or []
    robots_info.update(
        {
            "status": "loaded",
            "sitemaps": sitemaps,
            "raw_text_sample": response.text[:20_000],
        }
    )
    return parser, robots_info, sitemaps


def _parse_sitemap(xml_text: str) -> tuple[str, list[str]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return "invalid", []
    root_name = root.tag.rsplit("}", 1)[-1].lower()
    sitemap_type = "index" if root_name == "sitemapindex" else "urlset" if root_name == "urlset" else "unknown"
    locs: list[str] = []
    for element in root.iter():
        if element.tag.endswith("loc") and element.text:
            locs.append(element.text.strip())
    return sitemap_type, locs


def _load_sitemap_urls(
    client: httpx.Client,
    seed_url: str,
    config: CrawlConfig,
    allowed_hosts: set[str],
    robots_sitemaps: list[str],
) -> tuple[list[str], dict]:
    if not config.include_sitemap:
        return [], {"status": "disabled", "sitemap_files": [], "page_url_count": 0}
    sitemap_candidates = deque([_sitemap_url(seed_url), *robots_sitemaps])
    sitemap_urls: list[str] = []
    seen_sitemaps: set[str] = set()
    sitemap_files: list[dict] = []

    while sitemap_candidates and len(seen_sitemaps) < config.max_sitemap_files:
        sitemap = sitemap_candidates.popleft()
        normalized_sitemap = _normalize_url(sitemap, seed_url, config.ignored_query_params)
        if not normalized_sitemap or normalized_sitemap in seen_sitemaps:
            continue
        seen_sitemaps.add(normalized_sitemap)
        try:
            response, redirects, attempts = _fetch_with_redirect_checks(client, normalized_sitemap, config, allowed_hosts)
        except Exception as error:  # noqa: BLE001 - sitemap is advisory evidence; crawl can continue without it.
            sitemap_files.append({"url": normalized_sitemap, "status": "failed", "error": str(error)})
            continue
        if response.status_code >= 400:
            sitemap_files.append(
                {
                    "url": normalized_sitemap,
                    "status": "http_error",
                    "http_status_code": response.status_code,
                    "redirect_chain": redirects,
                    "fetch_attempts": attempts,
                }
            )
            continue
        sitemap_type, locations = _parse_sitemap(response.text)
        sitemap_files.append(
            {
                "url": normalized_sitemap,
                "final_url": str(response.url),
                "status": "loaded" if sitemap_type in {"index", "urlset"} else "invalid",
                "sitemap_type": sitemap_type,
                "location_count": len(locations),
                "http_status_code": response.status_code,
                "redirect_chain": redirects,
                "fetch_attempts": attempts,
            }
        )
        for loc in locations:
            normalized_url = _normalize_url(loc, seed_url, config.ignored_query_params)
            if not normalized_url or not _same_allowed_host(normalized_url, allowed_hosts):
                continue
            if sitemap_type == "index":
                if normalized_url not in seen_sitemaps:
                    sitemap_candidates.append(normalized_url)
            else:
                sitemap_urls.append(normalized_url)
            if len(sitemap_urls) >= config.max_sitemap_urls:
                return sitemap_urls, {
                    "status": "partial",
                    "sitemap_files": sitemap_files,
                    "page_url_count": len(sitemap_urls),
                    "max_sitemap_urls_reached": True,
                    "max_sitemap_files_reached": len(seen_sitemaps) >= config.max_sitemap_files,
                }
    return sitemap_urls, {
        "status": "completed" if sitemap_files else "not_available",
        "sitemap_files": sitemap_files,
        "page_url_count": len(sitemap_urls),
        "max_sitemap_urls_reached": False,
        "max_sitemap_files_reached": bool(sitemap_candidates),
    }


def _header_subset(headers: httpx.Headers) -> dict[str, str]:
    interesting = {
        "content-type",
        "content-language",
        "last-modified",
        "cache-control",
        "etag",
        "expires",
        "vary",
        "strict-transport-security",
        "content-security-policy",
        "x-frame-options",
        "x-content-type-options",
        "referrer-policy",
        "permissions-policy",
        "set-cookie",
    }
    return {
        key.lower(): value
        for key, value in headers.items()
        if key.lower() in interesting
    }


def _crawl_page(
    client: httpx.Client,
    candidate: CrawlCandidate,
    config: CrawlConfig,
    allowed_hosts: set[str],
) -> CrawledPage:
    request_started_at = monotonic()
    try:
        response, redirect_chain, fetch_attempts = _fetch_with_redirect_checks(client, candidate.url, config, allowed_hosts)
    except ResponseTooLarge as error:
        return CrawledPage(
            requested_url=candidate.url,
            final_url=candidate.url,
            depth=candidate.depth,
            source=candidate.source,
            parent_url=candidate.parent_url,
            status="too_large",
            error=str(error),
        )
    except httpx.TimeoutException:
        return CrawledPage(
            requested_url=candidate.url,
            final_url=candidate.url,
            depth=candidate.depth,
            source=candidate.source,
            parent_url=candidate.parent_url,
            status="timeout",
            error=f"The page did not respond within {config.timeout_seconds} seconds.",
        )
    except httpx.DecodingError as error:
        return _decompression_error_page(candidate, config, error)
    except Exception as error:  # noqa: BLE001 - page failures are recorded, not fatal after seed.
        if _is_socket_permission_error(error):
            return _socket_permission_error_page(candidate, error)
        return CrawledPage(
            requested_url=candidate.url,
            final_url=candidate.url,
            depth=candidate.depth,
            source=candidate.source,
            parent_url=candidate.parent_url,
            status="failed",
            error=str(error),
        )

    content_type = response.headers.get("content-type", "").lower()
    page = CrawledPage(
        requested_url=candidate.url,
        final_url=str(response.url),
        depth=candidate.depth,
        source=candidate.source,
        parent_url=candidate.parent_url,
        status="completed",
        http_status_code=response.status_code,
        content_type=content_type,
        response_bytes=len(response.content),
        response_time_ms=round((monotonic() - request_started_at) * 1000, 2),
        headers=_header_subset(response.headers),
        redirect_chain=redirect_chain,
        request_profile=fetch_attempts[-1]["request_profile"] if fetch_attempts else "crawler",
        fetch_attempts=fetch_attempts,
    )
    if response.status_code >= 400:
        if response.status_code == 401:
            page.status = "unauthorized"
            page.error = "HTTP 401 Unauthorized: the target page requires authentication."
        elif response.status_code == 403:
            page.status = "forbidden"
            page.error = (
                "HTTP 403 Forbidden: the target server denied the crawler request. "
                "This can happen when a website blocks automated HTTP clients."
            )
        elif response.status_code == 429:
            page.status = "rate_limited"
            page.error = "HTTP 429 Too Many Requests: the target server rate-limited the crawler."
        else:
            page.status = "failed"
            page.error = f"HTTP status {response.status_code}"
        return page
    if "text/html" not in content_type:
        page.status = "non_html"
        return page

    page.signals = extract_html_signals(response.text)
    page.signals["page_classification"] = classify_page(page.final_url, page.signals).to_dict()
    page.signals["page_fingerprint"] = fingerprint_page(page.final_url, page.signals).to_dict()
    static_file_records = [
        build_document_record(page.final_url, file_link, normalized_url).to_dict()
        for file_link in page.signals.get("file_links") or []
        for normalized_url in [normalize_document_url(file_link.get("href"), page.final_url)]
        if normalized_url
    ]
    inferred_link_records = [
        record.to_dict()
        for record in build_document_records_from_links(page.final_url, page.signals.get("links") or [])
    ]
    page.signals["document_links"] = merge_document_inventories(static_file_records, inferred_link_records)
    if config.store_html:
        page.html = response.text
    return page


def _discover_links(page: CrawledPage, config: CrawlConfig) -> list[str]:
    links = page.signals.get("links") or []
    language_links = page.signals.get("language_links") or []
    discovered: list[str] = []
    language_targets: set[str] = set()
    for link in language_links:
        normalized_url = _normalize_url(link.get("href"), page.final_url, config.ignored_query_params)
        if normalized_url:
            discovered.append(normalized_url)
            language_targets.add(normalized_url)
    for link in links[: config.max_links_per_page]:
        normalized_url = _normalize_url(link.get("href"), page.final_url, config.ignored_query_params)
        if normalized_url:
            discovered.append(normalized_url)
    return sorted(
        set(discovered),
        key=lambda url: (0 if url in language_targets else 1, *_priority(url)),
    )


def _aggregate_site_signals(pages: list[CrawledPage]) -> dict:
    completed_pages = [page for page in pages if page.status == "completed"]
    aggregate_links: list[str] = []
    page_summaries: list[dict] = []
    page_type_counts: dict[str, int] = {}
    pages_by_type: dict[str, list[str]] = {}
    document_inventory: list[dict] = []
    social_links: list[dict] = []
    language_links: list[dict] = []
    policy_links: list[dict] = []
    media_inventory: list[dict] = []
    media_links: list[dict] = []
    contact_emails: set[str] = set()
    contact_phone_numbers: set[str] = set()
    content_groups: dict[str, list[str]] = {}
    template_groups: dict[str, list[str]] = {}
    for page in completed_pages:
        aggregate_links.extend(page.signals.get("all_links", []))
        classification = page.signals.get("page_classification") or {}
        fingerprint = page.signals.get("page_fingerprint") or {}
        if fingerprint.get("content_fingerprint"):
            content_groups.setdefault(fingerprint["content_fingerprint"], []).append(page.final_url)
        if fingerprint.get("template_fingerprint"):
            template_groups.setdefault(fingerprint["template_fingerprint"], []).append(page.final_url)
        for page_type in classification.get("page_types") or ["content"]:
            page_type_counts[page_type] = page_type_counts.get(page_type, 0) + 1
            pages_by_type.setdefault(page_type, []).append(page.final_url)
        document_inventory.extend(page.signals.get("document_links") or [])
        social_links.extend(
            {"page_url": page.final_url, **link}
            for link in (page.signals.get("social_links") or [])
        )
        language_links.extend(
            {"page_url": page.final_url, **link}
            for link in (page.signals.get("language_links") or [])
        )
        policy_links.extend(
            {"page_url": page.final_url, **link}
            for link in (page.signals.get("policy_links") or [])
        )
        media_inventory.extend(
            {"page_url": page.final_url, **media}
            for media in (page.signals.get("media_elements") or [])
        )
        media_links.extend(
            {"page_url": page.final_url, **link}
            for link in (page.signals.get("media_links") or [])
        )
        contact_emails.update(str(email) for email in (page.signals.get("contact_emails") or []) if email)
        contact_phone_numbers.update(str(phone) for phone in (page.signals.get("contact_phone_numbers") or []) if phone)
        page_summaries.append(
            {
                "url": page.final_url,
                "depth": page.depth,
                "source": page.source,
                "title": page.signals.get("title"),
                "page_classification": classification,
                "page_fingerprint": fingerprint,
                "language": page.signals.get("language"),
                "http_status_code": page.http_status_code,
                "response_time_ms": page.response_time_ms,
                "response_bytes": page.response_bytes,
                "redirect_hop_count": len(page.redirect_chain),
                "link_count": page.signals.get("link_count", 0),
                "image_count": page.signals.get("image_count", 0),
                "images_missing_alt": page.signals.get("images_missing_alt", 0),
                "images_empty_alt": page.signals.get("images_empty_alt", 0),
                "form_controls_missing_labels": page.signals.get("form_controls_missing_labels", 0),
                "email_count": page.signals.get("email_count", 0),
                "phone_number_count": page.signals.get("phone_number_count", 0),
                "document_link_count": page.signals.get("document_link_count", 0),
                "media_element_count": page.signals.get("media_element_count", 0),
                "media_link_count": page.signals.get("media_link_count", 0),
                "media_without_captions_count": page.signals.get("media_without_captions_count", 0),
                "media_without_transcript_count": page.signals.get("media_without_transcript_count", 0),
                "social_link_count": page.signals.get("social_link_count", 0),
                "language_link_count": page.signals.get("language_link_count", 0),
                "has_last_updated": page.signals.get("has_last_updated", False),
                "has_skip_navigation": page.signals.get("has_skip_navigation", False),
                "has_header": page.signals.get("has_header", False),
                "has_footer": page.signals.get("has_footer", False),
                "has_nav": page.signals.get("has_nav", False),
                "has_main_landmark": page.signals.get("has_main_landmark", False),
                "under_construction_indicators": page.signals.get("under_construction_indicators", []),
                "soft_404_suspected": page.signals.get("soft_404_suspected", False),
                "generic_link_count": page.signals.get("generic_link_count", 0),
                "new_tab_without_warning_count": page.signals.get("new_tab_without_warning_count", 0),
                "table_count": page.signals.get("table_count", 0),
                "iframe_count": page.signals.get("iframe_count", 0),
            }
        )
    source_counts: dict[str, int] = {}
    for page in completed_pages:
        source_counts[page.source] = source_counts.get(page.source, 0) + 1
    return {
        "crawled_page_count": len(completed_pages),
        "crawl_source_counts": source_counts,
        "page_summaries": page_summaries,
        "page_type_counts": page_type_counts,
        "pages_by_type": {key: urls[:50] for key, urls in sorted(pages_by_type.items())},
        "document_inventory": document_inventory[:500],
        "duplicate_document_groups": group_duplicate_documents(document_inventory),
        "site_contact_emails": sorted(contact_emails)[:100],
        "site_contact_phone_numbers": sorted(contact_phone_numbers)[:100],
        "site_social_links": social_links[:100],
        "site_language_links": language_links[:100],
        "site_policy_links": policy_links[:100],
        "site_media_inventory": media_inventory[:500],
        "site_media_links": media_links[:500],
        "site_total_document_links": len(document_inventory),
        "site_total_media_elements": len(media_inventory),
        "site_total_media_links": len(media_links),
        "site_media_without_captions": sum(
            int(page.signals.get("media_without_captions_count", 0)) for page in completed_pages
        ),
        "site_media_without_transcripts": sum(
            int(page.signals.get("media_without_transcript_count", 0)) for page in completed_pages
        ),
        "site_total_social_links": len(social_links),
        "site_total_language_links": len(language_links),
        "site_total_policy_links": len(policy_links),
        "duplicate_content_groups": [
            {"content_fingerprint": fingerprint, "urls": urls[:50], "count": len(urls)}
            for fingerprint, urls in sorted(content_groups.items())
            if len(urls) > 1
        ],
        "template_groups": [
            {"template_fingerprint": fingerprint, "urls": urls[:50], "count": len(urls)}
            for fingerprint, urls in sorted(template_groups.items())
            if len(urls) > 1
        ],
        "unique_content_fingerprint_count": len(content_groups),
        "unique_template_fingerprint_count": len(template_groups),
        "site_titles": [page.signals.get("title") for page in completed_pages if page.signals.get("title")],
        "site_languages": sorted(
            {
                str(page.signals.get("language"))
                for page in completed_pages
                if page.signals.get("language")
            }
        ),
        "site_total_links": sum(int(page.signals.get("link_count", 0)) for page in completed_pages),
        "site_crawl_discovery_omitted_link_count": sum(
            int(page.signals.get("crawl_discovery_omitted_link_count", 0))
            for page in completed_pages
        ),
        "site_soft_404_suspected_count": sum(
            1 for page in completed_pages if page.signals.get("soft_404_suspected")
        ),
        "site_generic_link_count": sum(
            int(page.signals.get("generic_link_count", 0)) for page in completed_pages
        ),
        "site_new_tab_without_warning_count": sum(
            int(page.signals.get("new_tab_without_warning_count", 0)) for page in completed_pages
        ),
        "site_average_response_time_ms": round(
            sum(float(page.response_time_ms or 0) for page in completed_pages) / len(completed_pages),
            2,
        ) if completed_pages else 0,
        "site_total_images": sum(int(page.signals.get("image_count", 0)) for page in completed_pages),
        "site_images_missing_alt": sum(int(page.signals.get("images_missing_alt", 0)) for page in completed_pages),
        "site_images_empty_alt": sum(int(page.signals.get("images_empty_alt", 0)) for page in completed_pages),
        "site_form_controls_missing_labels": sum(
            int(page.signals.get("form_controls_missing_labels", 0)) for page in completed_pages
        ),
        "site_total_contact_emails": len(contact_emails),
        "site_total_contact_phone_numbers": len(contact_phone_numbers),
        "site_has_header": any(page.signals.get("has_header") for page in completed_pages),
        "site_has_footer": any(page.signals.get("has_footer") for page in completed_pages),
        "site_has_nav": any(page.signals.get("has_nav") for page in completed_pages),
        "site_has_main_landmark": any(page.signals.get("has_main_landmark") for page in completed_pages),
        "site_has_contact_link": any(page.signals.get("has_contact_link") for page in completed_pages),
        "site_has_about_link": any(page.signals.get("has_about_link") for page in completed_pages),
        "site_has_feedback_link": any(page.signals.get("has_feedback_link") for page in completed_pages),
        "site_has_help_link": any(page.signals.get("has_help_link") for page in completed_pages),
        "site_has_sitemap_link": any(page.signals.get("has_sitemap_link") for page in completed_pages),
        "site_has_search": any(page.signals.get("has_search") for page in completed_pages),
        "site_hindi_content_present": any(page.signals.get("hindi_content_present") for page in completed_pages),
        "site_under_construction_indicators": [
            {
                "page_url": page.final_url,
                "indicators": page.signals.get("under_construction_indicators", []),
            }
            for page in completed_pages
            if page.signals.get("under_construction_indicators")
        ],
        "site_all_images": [
            {
                "page_url": page.final_url,
                **image,
            }
            for page in completed_pages
            for image in (page.signals.get("all_images") or [])
        ][:500],
        "all_links": aggregate_links[:500],
    }


def aggregate_site_signals(*crawl_results: CrawlResult | None) -> dict:
    """Aggregate completed pages across acquisition passes while retaining source provenance."""

    pages = [
        page
        for crawl_result in crawl_results
        if crawl_result is not None
        for page in crawl_result.pages
    ]
    signals = _aggregate_site_signals(pages)
    signals["acquisition_passes"] = [
        {
            "requested_url": crawl_result.requested_url,
            "status": crawl_result.status,
            "stop_reason": crawl_result.stop_reason,
            "completed_page_count": len(crawl_result.completed_pages()),
            "attempted_page_count": len(crawl_result.pages),
            "sources": sorted({page.source for page in crawl_result.pages}),
        }
        for crawl_result in crawl_results
        if crawl_result is not None
    ]
    signals["acquisition_pass_count"] = len(signals["acquisition_passes"])
    return signals


def crawl_site(
    url: str,
    config: CrawlConfig | None = None,
    transport: httpx.BaseTransport | None = None,
    should_cancel: Callable[[], bool] | None = None,
    progress_callback: ProgressCallback | None = None,
    supplemental_urls: list[str] | None = None,
    supplemental_source: str = "rendered_link",
    crawl_seed: bool = True,
    initial_frontier: list[dict] | None = None,
    excluded_urls: set[str] | None = None,
) -> CrawlResult:
    config = config or CrawlConfig()
    started_at = _now_iso()
    started_monotonic = monotonic()
    config_snapshot = _config_summary(config)
    config_snapshot["crawl_seed"] = crawl_seed
    config_snapshot["supplemental_url_count"] = len(supplemental_urls or [])
    config_snapshot["supplemental_source"] = supplemental_source
    config_snapshot["initial_frontier_count"] = len(initial_frontier or [])
    config_snapshot["excluded_url_count"] = len(excluded_urls or set())
    normalized_seed_url = _normalize_url(url, ignored_query_params=config.ignored_query_params)
    if not normalized_seed_url:
        return CrawlResult(
            requested_url=url,
            audit_mode=config.audit_mode.value,
            status="failed",
            started_at=started_at,
            completed_at=_now_iso(),
            seed_policy={},
            config=config_snapshot,
            errors=["The URL is empty or uses an unsupported scheme."],
            stop_reason="invalid_seed_url",
            crawl_duration_seconds=_elapsed_seconds(started_monotonic),
        )

    seed_policy = evaluate_url_policy(normalized_seed_url, config.audit_mode)
    if not seed_policy.fetch_allowed:
        return CrawlResult(
            requested_url=normalized_seed_url,
            audit_mode=config.audit_mode.value,
            status="failed",
            started_at=started_at,
            completed_at=_now_iso(),
            seed_policy=seed_policy.to_dict(),
            config=config_snapshot,
            errors=[seed_policy.reason],
            stop_reason="url_policy_blocked_seed",
            crawl_duration_seconds=_elapsed_seconds(started_monotonic),
        )
    dns_policy = {}
    if config.validate_public_dns:
        seed_dns_policy = evaluate_dns_policy(seed_policy.hostname, config.audit_mode, config.dns_resolver)
        dns_policy = seed_dns_policy.to_dict()
        if not seed_dns_policy.fetch_allowed:
            return CrawlResult(
                requested_url=normalized_seed_url,
                audit_mode=config.audit_mode.value,
                status="failed",
                started_at=started_at,
                completed_at=_now_iso(),
                seed_policy=seed_policy.to_dict(),
                config=config_snapshot,
                dns_policy=dns_policy,
                errors=[seed_dns_policy.reason],
                stop_reason="dns_policy_blocked_seed",
                crawl_duration_seconds=_elapsed_seconds(started_monotonic),
            )

    allowed_hosts = _host_aliases(seed_policy.hostname)
    pages: list[CrawledPage] = []
    skipped_urls: list[SkippedUrl] = []
    errors: list[str] = []
    queued_urls: set[str] = set()
    visited_urls: set[str] = {
        normalized
        for excluded_url in (excluded_urls or set())
        if (normalized := _normalize_url(excluded_url, ignored_query_params=config.ignored_query_params))
    }
    query_variant_counts: dict[tuple[str, str, str], int] = {}
    discovered_count = 0
    completed_count = 0
    stop_reason = "queue_exhausted"
    limits_reached: list[str] = []
    queue = CrawlFrontier()

    if crawl_seed:
        queue.append(CrawlCandidate(normalized_seed_url, depth=0, source="seed"))
        queued_urls.add(normalized_seed_url)
        query_variant_counts[_query_variant_key(normalized_seed_url)] = 1
    for supplemental_url in supplemental_urls or []:
        normalized_supplemental_url = _normalize_url(
            supplemental_url,
            normalized_seed_url,
            config.ignored_query_params,
        )
        if not normalized_supplemental_url or normalized_supplemental_url in queued_urls:
            continue
        if len(queued_urls) >= config.max_discovered_urls:
            skipped_urls.append(
                SkippedUrl(
                    supplemental_url,
                    "Crawler discovered URL limit reached.",
                    supplemental_source,
                    0,
                    normalized_seed_url,
                )
            )
            limits_reached.append("max_discovered_urls")
            continue
        variant_key = _query_variant_key(normalized_supplemental_url)
        if query_variant_counts.get(variant_key, 0) >= config.max_query_variants_per_path:
            skipped_urls.append(
                SkippedUrl(
                    normalized_supplemental_url,
                    "Query variant limit reached for this path.",
                    supplemental_source,
                    0,
                    normalized_seed_url,
                )
            )
            limits_reached.append("max_query_variants_per_path")
            continue
        queue.append(
            CrawlCandidate(
                normalized_supplemental_url,
                depth=0,
                source=supplemental_source,
                parent_url=normalized_seed_url,
            )
        )
        queued_urls.add(normalized_supplemental_url)
        query_variant_counts[variant_key] = query_variant_counts.get(variant_key, 0) + 1
    for saved_candidate in initial_frontier or []:
        normalized_candidate_url = _normalize_url(
            str(saved_candidate.get("url") or ""),
            normalized_seed_url,
            config.ignored_query_params,
        )
        if (
            not normalized_candidate_url
            or normalized_candidate_url in queued_urls
            or normalized_candidate_url in visited_urls
        ):
            continue
        queue.append(
            CrawlCandidate(
                normalized_candidate_url,
                depth=max(int(saved_candidate.get("depth") or 0), 0),
                source=str(saved_candidate.get("source") or "resume"),
                parent_url=saved_candidate.get("parent_url"),
            )
        )
        queued_urls.add(normalized_candidate_url)

    headers = {"User-Agent": config.user_agent}
    with httpx.Client(
        headers=headers,
        timeout=config.timeout_seconds,
        follow_redirects=False,
        transport=transport,
    ) as client:
        robots_parser, robots_info, robots_sitemaps = _load_robots(
            client, normalized_seed_url, config, allowed_hosts
        )
        _emit_progress(
            progress_callback,
            "robots_checked",
            {
                "url": robots_info.get("url"),
                "status": robots_info.get("status"),
                "http_status_code": robots_info.get("http_status_code"),
                "sitemap_count": len(robots_sitemaps),
            },
        )
        sitemap_urls, sitemap_manifest = _load_sitemap_urls(
            client, normalized_seed_url, config, allowed_hosts, robots_sitemaps
        )
        _emit_progress(
            progress_callback,
            "sitemap_loaded",
            {
                "sitemap_url_count": len(sitemap_urls),
                "max_sitemap_urls": config.max_sitemap_urls,
                "sitemap_file_count": len(sitemap_manifest.get("sitemap_files") or []),
            },
        )
        for sitemap_url in sorted(set(sitemap_urls), key=_priority):
            variant_key = _query_variant_key(sitemap_url)
            if len(queued_urls) >= config.max_discovered_urls:
                skipped_urls.append(SkippedUrl(sitemap_url, "Crawler discovered URL limit reached.", "sitemap", 0))
                limits_reached.append("max_discovered_urls")
                continue
            if query_variant_counts.get(variant_key, 0) >= config.max_query_variants_per_path:
                skipped_urls.append(SkippedUrl(sitemap_url, "Query variant limit reached for this path.", "sitemap", 0))
                limits_reached.append("max_query_variants_per_path")
                continue
            if sitemap_url not in queued_urls and sitemap_url not in visited_urls:
                queue.append(CrawlCandidate(sitemap_url, depth=0, source="sitemap"))
                queued_urls.add(sitemap_url)
                query_variant_counts[variant_key] = query_variant_counts.get(variant_key, 0) + 1

        while queue and completed_count < config.max_pages:
            if should_cancel and should_cancel():
                stop_reason = "cancel_requested"
                break
            if monotonic() - started_monotonic > config.max_crawl_seconds:
                errors.append(f"Crawl time budget exceeded after {config.max_crawl_seconds} seconds.")
                stop_reason = "time_budget_exceeded"
                limits_reached.append("max_crawl_seconds")
                break
            candidate = queue.popleft()
            normalized_url = _normalize_url(candidate.url, ignored_query_params=config.ignored_query_params)
            if not normalized_url:
                skipped_urls.append(
                    SkippedUrl(candidate.url, "Unsupported or empty URL.", candidate.source, candidate.depth, candidate.parent_url)
                )
                continue
            if normalized_url in visited_urls:
                skipped_urls.append(
                    SkippedUrl(
                        normalized_url,
                        "URL was already visited.",
                        candidate.source,
                        candidate.depth,
                        candidate.parent_url,
                    )
                )
                continue
            visited_urls.add(normalized_url)
            discovered_count += 1

            policy = evaluate_url_policy(normalized_url, config.audit_mode)
            if not policy.fetch_allowed:
                skipped_urls.append(
                    SkippedUrl(normalized_url, policy.reason, candidate.source, candidate.depth, candidate.parent_url)
                )
                continue
            if config.same_host_only and not _same_allowed_host(normalized_url, allowed_hosts):
                skipped_urls.append(
                    SkippedUrl(
                        normalized_url,
                        "URL is outside the allowed same-host crawl scope.",
                        candidate.source,
                        candidate.depth,
                        candidate.parent_url,
                    )
                )
                continue
            if robots_parser and not robots_parser.can_fetch(config.user_agent, normalized_url):
                skipped_urls.append(
                    SkippedUrl(normalized_url, "Blocked by robots.txt.", candidate.source, candidate.depth, candidate.parent_url)
                )
                continue

            if should_cancel and should_cancel():
                stop_reason = "cancel_requested"
                break

            page = _crawl_page(client, candidate, config, allowed_hosts)
            pages.append(page)
            if page.status == "completed":
                completed_count += 1
            _emit_progress(
                progress_callback,
                "page_crawled",
                {
                    "requested_url": page.requested_url,
                    "final_url": page.final_url,
                    "status": page.status,
                    "http_status_code": page.http_status_code,
                    "depth": page.depth,
                    "source": page.source,
                    "request_profile": page.request_profile,
                    "completed_pages": completed_count,
                    "attempted_pages": len(pages),
                    "queued_urls": len(queue),
                    "discovered_urls": discovered_count,
                    "max_pages": config.max_pages,
                },
            )
            if page.status in {"failed", "forbidden", "unauthorized", "rate_limited", "decode_error"}:
                errors.append(f"{page.requested_url}: {page.error}")
            if page.status == "timeout":
                errors.append(f"{page.requested_url}: {page.error}")
            if page.status == "completed" and candidate.depth < config.max_depth:
                page_links = page.signals.get("links") or []
                language_target_urls = {
                    normalized_language_url
                    for link in (page.signals.get("language_links") or [])
                    if (
                        normalized_language_url := _normalize_url(
                            link.get("href"),
                            page.final_url,
                            config.ignored_query_params,
                        )
                    )
                }
                omitted_link_count = max(len(page_links) - config.max_links_per_page, 0)
                page.signals["crawl_discovery_link_count"] = min(len(page_links), config.max_links_per_page)
                page.signals["crawl_discovery_omitted_link_count"] = omitted_link_count
                if omitted_link_count:
                    limits_reached.append("max_links_per_page")
                    omitted_urls = []
                    for link in page_links[config.max_links_per_page:]:
                        normalized_omitted_url = _normalize_url(
                            link.get("href"),
                            page.final_url,
                            config.ignored_query_params,
                        )
                        if normalized_omitted_url:
                            omitted_urls.append(normalized_omitted_url)
                        if len(omitted_urls) >= 100:
                            break
                    for omitted_url in sorted(set(omitted_urls)):
                        skipped_urls.append(
                            SkippedUrl(
                                omitted_url,
                                (
                                    "Per-page link discovery limit reached; "
                                    f"{omitted_link_count} link(s) were outside this page's crawl-discovery budget."
                                ),
                                "link",
                                candidate.depth + 1,
                                page.final_url,
                            )
                        )
                for discovered_url in _discover_links(page, config):
                    if discovered_url in visited_urls:
                        skipped_urls.append(
                            SkippedUrl(
                                discovered_url,
                                "URL was already visited.",
                                "link",
                                candidate.depth + 1,
                                page.final_url,
                            )
                        )
                        continue
                    if discovered_url in queued_urls:
                        skipped_urls.append(
                            SkippedUrl(
                                discovered_url,
                                "URL was already queued.",
                                "link",
                                candidate.depth + 1,
                                page.final_url,
                            )
                        )
                        continue
                    if len(queued_urls) >= config.max_discovered_urls:
                        skipped_urls.append(
                            SkippedUrl(
                                discovered_url,
                                "Crawler discovered URL limit reached.",
                                "link",
                                candidate.depth + 1,
                                page.final_url,
                            )
                        )
                        limits_reached.append("max_discovered_urls")
                        continue
                    variant_key = _query_variant_key(discovered_url)
                    if query_variant_counts.get(variant_key, 0) >= config.max_query_variants_per_path:
                        skipped_urls.append(
                            SkippedUrl(
                                discovered_url,
                                "Query variant limit reached for this path.",
                                "link",
                                candidate.depth + 1,
                                page.final_url,
                            )
                        )
                        limits_reached.append("max_query_variants_per_path")
                        continue
                    if config.same_host_only and not _same_allowed_host(discovered_url, allowed_hosts):
                        skipped_urls.append(
                            SkippedUrl(
                                discovered_url,
                                "URL is outside the allowed same-host crawl scope.",
                                "link",
                                candidate.depth + 1,
                                page.final_url,
                            )
                        )
                        continue
                    queue.append(
                        CrawlCandidate(
                            discovered_url,
                            depth=candidate.depth + 1,
                            source=(
                                "language_link"
                                if discovered_url in language_target_urls
                                else "link"
                            ),
                            parent_url=page.final_url,
                        )
                    )
                    queued_urls.add(discovered_url)
                    query_variant_counts[variant_key] = query_variant_counts.get(variant_key, 0) + 1
            if len(pages) % config.checkpoint_interval_pages == 0:
                _emit_progress(
                    progress_callback,
                    "checkpoint",
                    {
                        "completed_pages": completed_count,
                        "attempted_pages": len(pages),
                        "frontier_url_count": len(queue),
                        "checkpoint": _live_crawl_checkpoint(
                            requested_url=normalized_seed_url,
                            config=config,
                            started_at=started_at,
                            seed_policy=seed_policy.to_dict(),
                            dns_policy=dns_policy,
                            pages=pages,
                            skipped_urls=skipped_urls,
                            errors=errors,
                            robots=robots_info,
                            sitemap_urls=sitemap_urls,
                            sitemap_manifest=sitemap_manifest,
                            discovered_count=discovered_count,
                            queue=queue,
                            visited_urls=visited_urls,
                            limits_reached=limits_reached,
                            started_monotonic=started_monotonic,
                        ),
                    },
                )

    completed_pages = [page for page in pages if page.status == "completed"]
    if stop_reason == "queue_exhausted" and completed_count >= config.max_pages and queue:
        stop_reason = "max_pages_reached"
        limits_reached.append("max_pages")
    if stop_reason in {"max_pages_reached", "time_budget_exceeded", "cancel_requested"}:
        _emit_progress(
            progress_callback,
            "crawl_limit_reached",
            {
                "stop_reason": stop_reason,
                "completed_pages": completed_count,
                "attempted_pages": len(pages),
                "queued_urls": len(queue),
                "max_pages": config.max_pages,
                "max_crawl_seconds": config.max_crawl_seconds,
            },
        )
    status = "completed" if completed_pages else "failed"
    if stop_reason == "cancel_requested":
        status = "cancelled"
    completeness_affecting_skips = [
        skipped_url
        for skipped_url in skipped_urls
        if _skip_affects_crawl_completeness(skipped_url)
    ]
    if completed_pages and (
        errors
        or completeness_affecting_skips
        or stop_reason in {"max_pages_reached", "time_budget_exceeded"}
    ):
        status = "partial"

    completed_url_set = {page.final_url for page in completed_pages}
    sitemap_url_set = set(sitemap_urls)
    sitemap_manifest.update(
        {
            "crawled_sitemap_url_count": len(sitemap_url_set & completed_url_set),
            "uncrawled_sitemap_url_count": len(sitemap_url_set - completed_url_set),
            "uncrawled_sitemap_urls": sorted(sitemap_url_set - completed_url_set)[:500],
            "crawl_coverage_percent": round(
                (len(sitemap_url_set & completed_url_set) / len(sitemap_url_set)) * 100,
                2,
            ) if sitemap_url_set else None,
        }
    )

    return CrawlResult(
        requested_url=normalized_seed_url,
        audit_mode=config.audit_mode.value,
        status=status,
        started_at=started_at,
        completed_at=_now_iso(),
        seed_policy=seed_policy.to_dict(),
        config=config_snapshot,
        dns_policy=dns_policy,
        pages=pages,
        skipped_urls=skipped_urls,
        errors=errors,
        robots=robots_info,
        sitemap_urls=sitemap_urls,
        sitemap_manifest=sitemap_manifest,
        discovered_url_count=discovered_count,
        stop_reason=stop_reason,
        frontier_url_count=len(queue),
        frontier_urls=queue.snapshot(),
        limits_reached=sorted(set(limits_reached)),
        crawl_duration_seconds=_elapsed_seconds(started_monotonic),
    )


def resume_crawl_site(
    previous_crawl: CrawlResult | dict,
    config: CrawlConfig,
    transport: httpx.BaseTransport | None = None,
    should_cancel: Callable[[], bool] | None = None,
    progress_callback: ProgressCallback | None = None,
) -> CrawlResult:
    """Continue an interrupted crawl from its persisted frontier.

    The returned result contains only newly acquired pages. Combine it with the
    previous result through the existing multi-pass aggregation path.
    """

    previous = previous_crawl.to_dict() if isinstance(previous_crawl, CrawlResult) else previous_crawl
    previous_pages = previous.get("pages") or []
    completed_urls = {
        str(page.get("final_url") or page.get("requested_url"))
        for page in previous_pages
        if isinstance(page, dict) and page.get("status") == "completed"
    }
    completed_urls.update(str(url) for url in (previous.get("visited_urls") or []) if url)
    frontier = [
        candidate
        for candidate in (previous.get("frontier_urls") or [])
        if isinstance(candidate, dict) and candidate.get("url")
    ]
    return crawl_site(
        str(previous.get("requested_url") or ""),
        config=config,
        transport=transport,
        should_cancel=should_cancel,
        progress_callback=progress_callback,
        crawl_seed=False,
        initial_frontier=frontier,
        excluded_urls=completed_urls,
    )


def merge_crawl_results(previous: CrawlResult, resumed: CrawlResult) -> CrawlResult:
    """Merge a resumed acquisition pass into its persisted predecessor."""

    pages_by_url: dict[str, CrawledPage] = {}
    for page in [*previous.pages, *resumed.pages]:
        key = page.final_url or page.requested_url
        pages_by_url[key] = page
    merged_pages = list(pages_by_url.values())
    merged_completed = [page for page in merged_pages if page.status == "completed"]
    status = resumed.status
    if merged_completed and resumed.status == "failed":
        status = "partial"
    return CrawlResult(
        requested_url=previous.requested_url,
        audit_mode=previous.audit_mode,
        status=status,
        started_at=previous.started_at,
        completed_at=resumed.completed_at,
        seed_policy=previous.seed_policy,
        config=resumed.config,
        dns_policy=previous.dns_policy or resumed.dns_policy,
        pages=merged_pages,
        skipped_urls=[*previous.skipped_urls, *resumed.skipped_urls],
        errors=[*previous.errors, *resumed.errors],
        robots=previous.robots or resumed.robots,
        sitemap_urls=sorted(set([*previous.sitemap_urls, *resumed.sitemap_urls])),
        sitemap_manifest=resumed.sitemap_manifest or previous.sitemap_manifest,
        discovered_url_count=previous.discovered_url_count + resumed.discovered_url_count,
        stop_reason=resumed.stop_reason,
        frontier_url_count=resumed.frontier_url_count,
        frontier_urls=resumed.frontier_urls,
        limits_reached=sorted(set([*previous.limits_reached, *resumed.limits_reached])),
        crawl_duration_seconds=round(
            float(previous.crawl_duration_seconds or 0) + float(resumed.crawl_duration_seconds or 0),
            3,
        ),
    )


def build_audit_page_from_crawl(crawl_result: CrawlResult) -> dict:
    completed_pages = crawl_result.completed_pages()
    if not completed_pages:
        return {
            "status": "failed",
            "error": "; ".join(crawl_result.errors) or "No HTML pages could be crawled.",
            "site_crawl": crawl_result.to_dict(),
            "url_policy": crawl_result.seed_policy,
        }

    primary_page = completed_pages[0]
    signals = dict(primary_page.signals)
    site_signals = aggregate_site_signals(crawl_result)
    for homepage_key, site_key in {
        "has_contact_link": "site_has_contact_link",
        "has_about_link": "site_has_about_link",
        "has_feedback_link": "site_has_feedback_link",
        "has_help_link": "site_has_help_link",
        "has_sitemap_link": "site_has_sitemap_link",
        "has_search": "site_has_search",
        "hindi_content_present": "site_hindi_content_present",
    }.items():
        signals[homepage_key] = bool(signals.get(homepage_key) or site_signals.get(site_key))
    signals["all_links"] = site_signals["all_links"]
    signals["image_count"] = site_signals["site_total_images"] or signals.get("image_count", 0)
    signals["images_missing_alt"] = site_signals["site_images_missing_alt"]
    signals["images_empty_alt"] = site_signals["site_images_empty_alt"]
    signals["all_images"] = site_signals["site_all_images"] or signals.get("all_images", [])
    signals["form_controls_missing_labels"] = site_signals["site_form_controls_missing_labels"]
    signals["under_construction_indicators"] = site_signals["site_under_construction_indicators"]
    signals["contact_emails"] = site_signals["site_contact_emails"]
    signals["contact_phone_numbers"] = site_signals["site_contact_phone_numbers"]
    signals["email_count"] = site_signals["site_total_contact_emails"]
    signals["phone_number_count"] = site_signals["site_total_contact_phone_numbers"]
    signals["document_link_count"] = site_signals["site_total_document_links"]
    signals["media_elements"] = site_signals["site_media_inventory"]
    signals["media_links"] = site_signals["site_media_links"]
    signals["media_element_count"] = site_signals["site_total_media_elements"]
    signals["media_link_count"] = site_signals["site_total_media_links"]
    signals["media_without_captions_count"] = site_signals["site_media_without_captions"]
    signals["media_without_transcript_count"] = site_signals["site_media_without_transcripts"]
    signals["social_links"] = site_signals["site_social_links"]
    signals["social_link_count"] = site_signals["site_total_social_links"]
    signals["language_links"] = site_signals["site_language_links"]
    signals["language_link_count"] = site_signals["site_total_language_links"]
    signals["policy_links"] = site_signals["site_policy_links"]
    signals["policy_link_count"] = site_signals["site_total_policy_links"]
    signals["has_header"] = bool(signals.get("has_header") or site_signals["site_has_header"])
    signals["has_footer"] = bool(signals.get("has_footer") or site_signals["site_has_footer"])
    signals["has_nav"] = bool(signals.get("has_nav") or site_signals["site_has_nav"])
    signals["has_main_landmark"] = bool(signals.get("has_main_landmark") or site_signals["site_has_main_landmark"])

    return {
        "status": "completed",
        "requested_url": crawl_result.requested_url,
        "final_url": primary_page.final_url,
        "http_status_code": primary_page.http_status_code,
        "headers": primary_page.headers,
        "is_https": primary_page.final_url.startswith("https"),
        "content_type": primary_page.content_type,
        "domain_policy_status": crawl_result.seed_policy.get("domain_status"),
        "is_gov_in_domain": crawl_result.seed_policy.get("is_official_government_domain"),
        "is_eligible_gigw_domain": (
            crawl_result.seed_policy.get("is_official_government_domain")
            or crawl_result.seed_policy.get("is_eligible_institution_domain")
        ),
        "audit_mode": crawl_result.audit_mode,
        "url_policy": crawl_result.seed_policy,
        "site_crawl": crawl_result.to_dict(),
        "site_signals": site_signals,
        **signals,
    }


def build_audit_page_from_crawls(
    primary_crawl: CrawlResult,
    *supplemental_crawls: CrawlResult,
) -> dict:
    """Build scanner input from every completed acquisition pass.

    The homepage/seed page remains the primary page for homepage-specific
    signals, while site-wide fields and scanner evidence locations include
    supplemental rendered-route crawls.
    """

    page = build_audit_page_from_crawl(primary_crawl)
    if page.get("status") == "failed" or not supplemental_crawls:
        return page

    crawl_results = (primary_crawl, *supplemental_crawls)
    site_signals = aggregate_site_signals(*crawl_results)
    combined_crawl = primary_crawl.to_dict()
    combined_crawl["pages"] = [
        page_record
        for crawl_result in crawl_results
        for page_record in (crawl_result.to_dict().get("pages") or [])
    ]
    combined_crawl["skipped_urls"] = [
        skipped
        for crawl_result in crawl_results
        for skipped in (crawl_result.to_dict().get("skipped_urls") or [])
    ]
    combined_crawl["errors"] = [
        error
        for crawl_result in crawl_results
        for error in crawl_result.errors
    ]
    combined_crawl["acquisition_passes"] = site_signals["acquisition_passes"]
    combined_crawl["acquisition_pass_count"] = site_signals["acquisition_pass_count"]

    for homepage_key, site_key in {
        "has_contact_link": "site_has_contact_link",
        "has_about_link": "site_has_about_link",
        "has_feedback_link": "site_has_feedback_link",
        "has_help_link": "site_has_help_link",
        "has_sitemap_link": "site_has_sitemap_link",
        "has_search": "site_has_search",
        "hindi_content_present": "site_hindi_content_present",
    }.items():
        page[homepage_key] = bool(page.get(homepage_key) or site_signals.get(site_key))
    for page_key, site_key in {
        "all_links": "all_links",
        "image_count": "site_total_images",
        "images_missing_alt": "site_images_missing_alt",
        "images_empty_alt": "site_images_empty_alt",
        "all_images": "site_all_images",
        "form_controls_missing_labels": "site_form_controls_missing_labels",
        "under_construction_indicators": "site_under_construction_indicators",
        "contact_emails": "site_contact_emails",
        "contact_phone_numbers": "site_contact_phone_numbers",
        "email_count": "site_total_contact_emails",
        "phone_number_count": "site_total_contact_phone_numbers",
        "document_link_count": "site_total_document_links",
        "media_elements": "site_media_inventory",
        "media_links": "site_media_links",
        "media_element_count": "site_total_media_elements",
        "media_link_count": "site_total_media_links",
        "media_without_captions_count": "site_media_without_captions",
        "media_without_transcript_count": "site_media_without_transcripts",
        "social_links": "site_social_links",
        "social_link_count": "site_total_social_links",
        "language_links": "site_language_links",
        "language_link_count": "site_total_language_links",
        "policy_links": "site_policy_links",
        "policy_link_count": "site_total_policy_links",
    }.items():
        page[page_key] = site_signals.get(site_key)
    for page_key, site_key in {
        "has_header": "site_has_header",
        "has_footer": "site_has_footer",
        "has_nav": "site_has_nav",
        "has_main_landmark": "site_has_main_landmark",
    }.items():
        page[page_key] = bool(page.get(page_key) or site_signals.get(site_key))

    page["site_crawl"] = combined_crawl
    page["site_signals"] = site_signals
    return page
