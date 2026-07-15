from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from time import monotonic, sleep
from typing import Any, Callable
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

import httpx

from app.core.config import get_settings
from app.core.enums import AuditMode
from app.crawler.url_policy import DnsResolver, evaluate_dns_policy, evaluate_url_policy, resolve_hostname_addresses


SKIPPED_LINK_SCHEMES = ("mailto:", "tel:", "javascript:", "data:", "#")


@dataclass(frozen=True)
class LinkCheckConfig:
    audit_mode: AuditMode = AuditMode.READINESS
    max_links: int = 500
    timeout_seconds: float = 10.0
    max_redirects: int = 10
    max_total_seconds: float = 120.0
    max_retries: int = 1
    retry_backoff_seconds: float = 0.25
    max_retry_after_seconds: float = 10.0
    retry_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)
    validate_public_dns: bool = True
    user_agent: str = field(default_factory=lambda: get_settings().crawler_user_agent)
    dns_resolver: DnsResolver = resolve_hostname_addresses

    def __post_init__(self) -> None:
        if self.max_links < 1:
            raise ValueError("max_links must be at least 1.")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if self.max_redirects < 0:
            raise ValueError("max_redirects must be zero or greater.")
        if self.max_total_seconds <= 0:
            raise ValueError("max_total_seconds must be greater than zero.")
        if self.max_retries < 0:
            raise ValueError("max_retries must be zero or greater.")
        if self.retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be zero or greater.")
        if self.max_retry_after_seconds < 0:
            raise ValueError("max_retry_after_seconds must be zero or greater.")


@dataclass(frozen=True)
class LinkCheckResult:
    url: str
    source_pages: list[str]
    status: str
    link_texts: list[str]
    http_status_code: int | None = None
    final_url: str | None = None
    method: str | None = None
    error: str | None = None
    is_internal: bool = False
    redirect_chain: list[dict[str, Any]] = field(default_factory=list)
    fetch_attempts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def broken(self) -> bool:
        return self.status == "broken"

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "source_pages": self.source_pages,
            "status": self.status,
            "link_texts": self.link_texts,
            "http_status_code": self.http_status_code,
            "final_url": self.final_url,
            "method": self.method,
            "error": self.error,
            "is_internal": self.is_internal,
            "redirect_chain": self.redirect_chain,
            "redirect_hop_count": len(self.redirect_chain),
            "fetch_attempts": self.fetch_attempts,
            "fetch_attempt_count": len(self.fetch_attempts),
            "broken": self.broken,
        }


def _canonical_link_url(href: str | None, base_url: str | None) -> str | None:
    candidate = (href or "").strip()
    if not candidate or candidate.lower().startswith(SKIPPED_LINK_SCHEMES):
        return None
    absolute_url, _fragment = urldefrag(urljoin(base_url or "", candidate))
    parsed = urlsplit(absolute_url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def _seed_hosts(crawl: dict[str, Any] | None) -> set[str]:
    requested = (crawl or {}).get("requested_url") or ""
    hostname = (urlsplit(requested).hostname or "").lower()
    if not hostname:
        return set()
    hosts = {hostname}
    if hostname.startswith("www."):
        hosts.add(hostname[4:])
    else:
        hosts.add(f"www.{hostname}")
    return hosts


def _collect_link_targets(crawl: dict[str, Any] | None, max_links: int) -> tuple[list[dict[str, Any]], int]:
    by_url: dict[str, dict[str, Any]] = {}
    for page in (crawl or {}).get("pages") or []:
        if not isinstance(page, dict) or page.get("status") != "completed":
            continue
        page_url = page.get("final_url") or page.get("requested_url")
        for link in (page.get("signals") or {}).get("links") or []:
            url = _canonical_link_url(link.get("href"), page_url)
            if not url:
                continue
            record = by_url.setdefault(url, {"url": url, "source_pages": set(), "link_texts": set()})
            record["source_pages"].add(str(page_url))
            if link.get("text"):
                record["link_texts"].add(str(link.get("text")))
    targets = []
    for record in by_url.values():
        targets.append(
            {
                "url": record["url"],
                "source_pages": sorted(record["source_pages"]),
                "link_texts": sorted(record["link_texts"])[:10],
            }
        )
    sorted_targets = sorted(targets, key=lambda item: (len(item["source_pages"]) * -1, item["url"]))
    return sorted_targets[:max_links], len(sorted_targets)


def _method_for_status(status_code: int) -> str:
    return "ok" if status_code < 400 else "broken"


def _validate_request_url(url: str, config: LinkCheckConfig) -> str | None:
    policy = evaluate_url_policy(url, config.audit_mode)
    if not policy.fetch_allowed:
        return policy.reason
    if config.validate_public_dns:
        dns_policy = evaluate_dns_policy(policy.hostname, config.audit_mode, config.dns_resolver)
        if not dns_policy.fetch_allowed:
            return f"DNS safety check failed: {dns_policy.reason}"
    return None


def _retry_delay(response: httpx.Response | None, config: LinkCheckConfig, retry_index: int) -> float:
    retry_after = (response.headers.get("retry-after") if response is not None else None) or ""
    try:
        retry_after_seconds = float(retry_after)
    except ValueError:
        retry_after_seconds = 0.0
    return (
        min(retry_after_seconds, config.max_retry_after_seconds)
        if retry_after_seconds > 0
        else config.retry_backoff_seconds * (2 ** retry_index)
    )


def _request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    config: LinkCheckConfig,
) -> tuple[httpx.Response, list[dict[str, Any]]]:
    attempts: list[dict[str, Any]] = []
    for retry_index in range(config.max_retries + 1):
        try:
            response = client.request(method, url, follow_redirects=False)
        except (
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.ReadError,
            httpx.RemoteProtocolError,
            httpx.NetworkError,
        ) as error:
            will_retry = retry_index < config.max_retries
            delay_seconds = _retry_delay(None, config, retry_index) if will_retry else 0.0
            attempts.append(
                {
                    "url": url,
                    "method": method,
                    "attempt": retry_index + 1,
                    "error": str(error),
                    "will_retry": will_retry,
                    "retry_delay_seconds": delay_seconds,
                }
            )
            if will_retry:
                if delay_seconds > 0:
                    sleep(delay_seconds)
                continue
            raise
        will_retry = response.status_code in config.retry_status_codes and retry_index < config.max_retries
        delay_seconds = _retry_delay(response, config, retry_index) if will_retry else 0.0
        attempts.append(
            {
                "url": url,
                "method": method,
                "attempt": retry_index + 1,
                "http_status_code": response.status_code,
                "will_retry": will_retry,
                "retry_delay_seconds": delay_seconds,
            }
        )
        if will_retry:
            if delay_seconds > 0:
                sleep(delay_seconds)
            continue
        return response, attempts
    raise httpx.RequestError("Link check retry loop ended without a response.")


def _request_with_validated_redirects(
    client: httpx.Client,
    url: str,
    method: str,
    config: LinkCheckConfig,
) -> tuple[httpx.Response | None, str | None, list[dict[str, Any]], list[dict[str, Any]]]:
    current_url = url
    current_method = method
    visited: set[str] = set()
    redirect_chain: list[dict[str, Any]] = []
    fetch_attempts: list[dict[str, Any]] = []
    for _redirect_count in range(config.max_redirects + 1):
        safety_error = _validate_request_url(current_url, config)
        if safety_error:
            return None, f"Redirect target blocked by URL policy: {safety_error}", redirect_chain, fetch_attempts
        if current_url in visited:
            return None, "Redirect loop detected.", redirect_chain, fetch_attempts
        visited.add(current_url)

        response, attempts = _request_with_retry(client, current_method, current_url, config)
        fetch_attempts.extend(attempts)
        if response.status_code not in {301, 302, 303, 307, 308}:
            return response, None, redirect_chain, fetch_attempts
        location = response.headers.get("location")
        if not location:
            return response, None, redirect_chain, fetch_attempts
        next_url = urljoin(str(response.url), location)
        redirect_chain.append(
            {
                "from_url": str(response.url),
                "to_url": next_url,
                "http_status_code": response.status_code,
            }
        )
        current_url = next_url
        if response.status_code == 303:
            current_method = "GET"
    return None, f"Redirect limit exceeded ({config.max_redirects}).", redirect_chain, fetch_attempts


def _check_one_link(
    client: httpx.Client,
    target: dict[str, Any],
    config: LinkCheckConfig,
    seed_hosts: set[str],
) -> LinkCheckResult:
    url = target["url"]
    parsed = urlsplit(url)
    hostname = parsed.hostname or ""
    is_internal = hostname.lower() in seed_hosts
    safety_error = _validate_request_url(url, config)
    if safety_error:
        return LinkCheckResult(
            url=url,
            source_pages=target["source_pages"],
            link_texts=target["link_texts"],
            status="blocked",
            error=safety_error,
            is_internal=is_internal,
        )

    try:
        response, redirect_error, redirect_chain, fetch_attempts = _request_with_validated_redirects(
            client, url, "HEAD", config
        )
        method = "HEAD"
        if redirect_error:
            return LinkCheckResult(
                url=url,
                source_pages=target["source_pages"],
                link_texts=target["link_texts"],
                status="blocked",
                error=redirect_error,
                is_internal=is_internal,
                redirect_chain=redirect_chain,
                fetch_attempts=fetch_attempts,
            )
        if response is not None and response.status_code in {405, 403}:
            response, redirect_error, get_redirect_chain, get_attempts = _request_with_validated_redirects(
                client, url, "GET", config
            )
            redirect_chain.extend(get_redirect_chain)
            fetch_attempts.extend(get_attempts)
            method = "GET"
        if redirect_error:
            return LinkCheckResult(
                url=url,
                source_pages=target["source_pages"],
                link_texts=target["link_texts"],
                status="blocked",
                error=redirect_error,
                is_internal=is_internal,
                redirect_chain=redirect_chain,
                fetch_attempts=fetch_attempts,
            )
        if response is None:
            raise httpx.RequestError("Link check ended without an HTTP response.")
        return LinkCheckResult(
            url=url,
            source_pages=target["source_pages"],
            link_texts=target["link_texts"],
            status=_method_for_status(response.status_code),
            http_status_code=response.status_code,
            final_url=str(response.url),
            method=method,
            is_internal=is_internal,
            redirect_chain=redirect_chain,
            fetch_attempts=fetch_attempts,
        )
    except httpx.TimeoutException as error:
        return LinkCheckResult(
            url=url,
            source_pages=target["source_pages"],
            link_texts=target["link_texts"],
            status="timeout",
            error=str(error),
            is_internal=is_internal,
            fetch_attempts=locals().get("fetch_attempts", []),
        )
    except httpx.HTTPError as error:
        return LinkCheckResult(
            url=url,
            source_pages=target["source_pages"],
            link_texts=target["link_texts"],
            status="failed",
            error=str(error),
            is_internal=is_internal,
            fetch_attempts=locals().get("fetch_attempts", []),
        )


def check_links(
    crawl: dict[str, Any] | None,
    config: LinkCheckConfig | None = None,
    transport: httpx.BaseTransport | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    config = config or LinkCheckConfig()
    targets, discovered_link_count = _collect_link_targets(crawl, config.max_links)
    seed_hosts = _seed_hosts(crawl)
    results: list[dict[str, Any]] = []
    stopped_reason: str | None = None
    started_at = monotonic()
    with httpx.Client(
        timeout=config.timeout_seconds,
        headers={"User-Agent": config.user_agent, "Accept": "*/*", "Accept-Encoding": "identity"},
        transport=transport,
    ) as client:
        for target in targets:
            if should_cancel and should_cancel():
                stopped_reason = "cancel_requested"
                break
            if monotonic() - started_at > config.max_total_seconds:
                stopped_reason = "time_budget_exceeded"
                break
            results.append(_check_one_link(client, target, config, seed_hosts).to_dict())

    status_counts = Counter(result["status"] for result in results)
    broken_by_source: dict[str, list[str]] = defaultdict(list)
    for result in results:
        if result.get("broken"):
            for source_page in result.get("source_pages") or []:
                broken_by_source[source_page].append(result["url"])

    if stopped_reason == "cancel_requested":
        status = "cancelled"
    elif stopped_reason:
        status = "partial"
    elif targets:
        status = "completed"
    else:
        status = "not_applicable"

    return {
        "schema_version": "1.0",
        "status": status,
        "links": results,
        "summary": {
            "target_count": len(targets),
            "discovered_link_count": discovered_link_count,
            "truncated_count": max(discovered_link_count - len(targets), 0),
            "limit_reached": discovered_link_count > len(targets),
            "checked_count": len(results),
            "remaining_count": max(len(targets) - len(results), 0),
            "ok_count": status_counts.get("ok", 0),
            "broken_count": sum(1 for result in results if result.get("broken")),
            "unverified_count": sum(
                status_counts.get(status, 0)
                for status in ("failed", "blocked", "timeout")
            ),
            "internal_count": sum(1 for result in results if result.get("is_internal")),
            "external_count": sum(1 for result in results if not result.get("is_internal")),
            "status_counts": dict(status_counts),
            "broken_by_source": {key: value[:50] for key, value in sorted(broken_by_source.items())},
            "max_links": config.max_links,
            "max_total_seconds": config.max_total_seconds,
            "max_retries": config.max_retries,
            "retried_link_count": sum(
                1 for result in results if int(result.get("fetch_attempt_count") or 0) > 1
            ),
            "stopped_reason": stopped_reason,
            "link_check_note": (
                "Passive link status evidence was collected with bounded HEAD requests and GET fallback "
                "for servers that do not support HEAD. Only HTTP error responses are classified as broken; "
                "blocked, failed and timed-out requests remain unverified. No forms or state-changing actions "
                "are performed."
            ),
        },
    }


def merge_link_checks(*link_checks: dict[str, Any] | None) -> dict[str, Any]:
    """Merge passive link-check passes without losing source-page provenance."""

    merged_by_url: dict[str, dict[str, Any]] = {}
    pass_statuses: list[str] = []
    pass_summaries: list[dict[str, Any]] = []
    for link_check in link_checks:
        if not link_check:
            continue
        pass_statuses.append(str(link_check.get("status") or "unknown"))
        pass_summaries.append(dict(link_check.get("summary") or {}))
        for link in link_check.get("links") or []:
            if not isinstance(link, dict) or not link.get("url"):
                continue
            url = str(link["url"])
            existing = merged_by_url.get(url)
            if not existing:
                merged_by_url[url] = {
                    **link,
                    "source_pages": list(link.get("source_pages") or []),
                    "link_texts": list(link.get("link_texts") or []),
                    "observed_statuses": [link.get("status")],
                }
                continue
            existing["source_pages"] = sorted(
                set(existing.get("source_pages") or []) | set(link.get("source_pages") or [])
            )
            existing["link_texts"] = sorted(
                set(existing.get("link_texts") or []) | set(link.get("link_texts") or [])
            )[:20]
            existing["observed_statuses"] = list(
                dict.fromkeys([*(existing.get("observed_statuses") or []), link.get("status")])
            )
            if existing.get("status") != "broken" and link.get("status") == "broken":
                existing.update(
                    {
                        key: value
                        for key, value in link.items()
                        if key not in {"source_pages", "link_texts"}
                    }
                )

    links = sorted(merged_by_url.values(), key=lambda item: str(item.get("url")))
    status_counts = Counter(str(link.get("status") or "unknown") for link in links)
    broken_by_source: dict[str, list[str]] = defaultdict(list)
    for link in links:
        if link.get("broken"):
            for source_page in link.get("source_pages") or []:
                broken_by_source[str(source_page)].append(str(link.get("url")))
    status = (
        "cancelled"
        if "cancelled" in pass_statuses
        else "partial"
        if "partial" in pass_statuses
        else "completed"
        if links
        else "not_applicable"
    )
    return {
        "schema_version": "1.0",
        "status": status,
        "links": links,
        "summary": {
            "pass_count": len(pass_statuses),
            "pass_summaries": pass_summaries,
            "discovered_link_count": sum(
                int(summary.get("discovered_link_count") or summary.get("target_count") or 0)
                for summary in pass_summaries
            ),
            "target_count": sum(int(summary.get("target_count") or 0) for summary in pass_summaries),
            "truncated_count": sum(int(summary.get("truncated_count") or 0) for summary in pass_summaries),
            "limit_reached": any(bool(summary.get("limit_reached")) for summary in pass_summaries),
            "checked_count": len(links),
            "remaining_count": sum(int(summary.get("remaining_count") or 0) for summary in pass_summaries),
            "retried_link_count": sum(int(summary.get("retried_link_count") or 0) for summary in pass_summaries),
            "ok_count": status_counts.get("ok", 0),
            "broken_count": sum(1 for link in links if link.get("broken")),
            "unverified_count": sum(status_counts.get(value, 0) for value in ("failed", "blocked", "timeout")),
            "internal_count": sum(1 for link in links if link.get("is_internal")),
            "external_count": sum(1 for link in links if not link.get("is_internal")),
            "status_counts": dict(status_counts),
            "broken_by_source": {key: value[:50] for key, value in sorted(broken_by_source.items())},
            "link_check_note": (
                "Passive link evidence from primary and supplemental acquisition passes was merged by URL "
                "while preserving all source pages and observed statuses."
            ),
        },
    }
