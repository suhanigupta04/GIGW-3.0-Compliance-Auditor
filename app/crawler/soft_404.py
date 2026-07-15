from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit
from uuid import uuid4

import httpx

from app.core.config import get_settings
from app.core.enums import AuditMode
from app.crawler.evidence_extractor import extract_html_signals
from app.crawler.page_fingerprint import fingerprint_page
from app.crawler.url_policy import DnsResolver, evaluate_dns_policy, evaluate_url_policy, resolve_hostname_addresses


SOFT_404_TITLE_PHRASES = (
    "404",
    "not found",
    "page unavailable",
    "page does not exist",
    "page doesn't exist",
)


@dataclass(frozen=True)
class Soft404Config:
    audit_mode: AuditMode = AuditMode.READINESS
    timeout_seconds: float = 15.0
    max_redirects: int = 5
    max_response_bytes: int = 2_000_000
    similarity_threshold: float = 0.8
    validate_public_dns: bool = True
    user_agent: str = field(default_factory=lambda: get_settings().crawler_user_agent)
    dns_resolver: DnsResolver = resolve_hostname_addresses

    def __post_init__(self) -> None:
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if self.max_redirects < 0:
            raise ValueError("max_redirects must be zero or greater.")
        if self.max_response_bytes < 1024:
            raise ValueError("max_response_bytes must be at least 1024 bytes.")
        if not 0 < self.similarity_threshold <= 1:
            raise ValueError("similarity_threshold must be between zero and one.")


def _missing_url(url: str) -> str:
    parsed = urlsplit(url)
    return urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            f"/.well-known/gigw-audit-missing-{uuid4().hex}",
            "",
            "",
        )
    )


def _validate_target(url: str, config: Soft404Config) -> str | None:
    policy = evaluate_url_policy(url, config.audit_mode)
    if not policy.fetch_allowed:
        return policy.reason
    if config.validate_public_dns:
        dns_policy = evaluate_dns_policy(policy.hostname, config.audit_mode, config.dns_resolver)
        if not dns_policy.fetch_allowed:
            return f"DNS safety check failed: {dns_policy.reason}"
    return None


def _fetch_baseline(
    client: httpx.Client,
    url: str,
    config: Soft404Config,
) -> tuple[httpx.Response | None, list[dict[str, Any]], str | None]:
    current_url = url
    seed_hostname = (urlsplit(url).hostname or "").lower()
    redirects: list[dict[str, Any]] = []
    visited: set[str] = set()
    for _ in range(config.max_redirects + 1):
        safety_error = _validate_target(current_url, config)
        if safety_error:
            return None, redirects, safety_error
        if current_url in visited:
            return None, redirects, "Redirect loop detected."
        visited.add(current_url)
        response = client.get(current_url, follow_redirects=False)
        if len(response.content) > config.max_response_bytes:
            return None, redirects, "Soft-404 baseline response exceeded the size limit."
        if response.status_code not in {301, 302, 303, 307, 308}:
            return response, redirects, None
        location = response.headers.get("location")
        if not location:
            return response, redirects, None
        next_url = urljoin(str(response.url), location)
        if (urlsplit(next_url).hostname or "").lower() != seed_hostname:
            return None, redirects, "Soft-404 baseline redirect left the audited hostname."
        redirects.append(
            {
                "from_url": str(response.url),
                "to_url": next_url,
                "http_status_code": response.status_code,
            }
        )
        current_url = next_url
    return None, redirects, f"Redirect limit exceeded ({config.max_redirects})."


def _normalized_text(value: Any, limit: int = 4000) -> str:
    return " ".join(str(value or "").lower().split())[:limit]


def _similarity(left: Any, right: Any) -> float:
    normalized_left = _normalized_text(left)
    normalized_right = _normalized_text(right)
    if not normalized_left or not normalized_right:
        return 0.0
    return SequenceMatcher(None, normalized_left, normalized_right).ratio()


def _baseline_has_missing_page_signature(signals: dict[str, Any]) -> bool:
    title = _normalized_text(signals.get("title"), limit=300)
    return bool(
        signals.get("soft_404_suspected")
        or any(phrase in title for phrase in SOFT_404_TITLE_PHRASES)
    )


def _comparison(signals: dict[str, Any], baseline_signals: dict[str, Any]) -> dict[str, Any]:
    text_similarity = _similarity(
        signals.get("visible_text_sample"),
        baseline_signals.get("visible_text_sample"),
    )
    title_similarity = _similarity(signals.get("title"), baseline_signals.get("title"))
    candidate_fingerprint = signals.get("page_fingerprint") or {}
    baseline_fingerprint = fingerprint_page("soft-404-baseline", baseline_signals).to_dict()
    template_match = bool(
        candidate_fingerprint.get("template_fingerprint")
        and candidate_fingerprint.get("template_fingerprint") == baseline_fingerprint.get("template_fingerprint")
    )
    content_match = bool(
        candidate_fingerprint.get("content_fingerprint")
        and candidate_fingerprint.get("content_fingerprint") == baseline_fingerprint.get("content_fingerprint")
    )
    combined_similarity = max(
        text_similarity,
        (text_similarity * 0.8) + (title_similarity * 0.2),
        1.0 if content_match else 0.0,
    )
    return {
        "text_similarity": round(text_similarity, 3),
        "title_similarity": round(title_similarity, 3),
        "combined_similarity": round(combined_similarity, 3),
        "template_fingerprint_match": template_match,
        "content_fingerprint_match": content_match,
        "baseline_fingerprint": baseline_fingerprint,
    }


def probe_soft_404s(
    crawl: dict[str, Any] | None,
    config: Soft404Config | None = None,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    config = config or Soft404Config()
    requested_url = (crawl or {}).get("requested_url")
    if not requested_url:
        return {
            "schema_version": "1.0",
            "status": "not_available",
            "pages": [],
            "summary": {"confirmed_count": 0, "suspected_count": 0, "note": "No crawl URL was available."},
        }

    missing_url = _missing_url(str(requested_url))
    response: httpx.Response | None = None
    redirects: list[dict[str, Any]] = []
    baseline_error: str | None = None
    try:
        with httpx.Client(
            timeout=config.timeout_seconds,
            headers={
                "User-Agent": config.user_agent,
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                "Accept-Encoding": "identity",
            },
            transport=transport,
        ) as client:
            response, redirects, baseline_error = _fetch_baseline(client, missing_url, config)
    except httpx.HTTPError as http_error:
        baseline_error = str(http_error)

    if response is None:
        return {
            "schema_version": "1.0",
            "status": "unavailable",
            "baseline": {
                "requested_url": missing_url,
                "redirect_chain": redirects,
                "error": baseline_error,
            },
            "pages": [],
            "summary": {
                "confirmed_count": 0,
                "suspected_count": 0,
                "note": "The controlled missing-path baseline could not be collected.",
            },
        }

    content_type = response.headers.get("content-type", "").lower()
    baseline_signals = extract_html_signals(response.text) if "html" in content_type else {}
    baseline_text = baseline_signals.get("visible_text_sample") or ""
    baseline_has_missing_signature = _baseline_has_missing_page_signature(baseline_signals)
    baseline_is_soft = bool(
        200 <= response.status_code < 300
        and "html" in content_type
        and baseline_has_missing_signature
    )
    page_results: list[dict[str, Any]] = []
    for page in (crawl or {}).get("pages") or []:
        if not isinstance(page, dict) or page.get("status") != "completed":
            continue
        signals = page.get("signals") or {}
        phrase_suspected = bool(signals.get("soft_404_suspected"))
        comparison = _comparison(signals, baseline_signals)
        confirmed = bool(
            baseline_is_soft
            and phrase_suspected
            and comparison["combined_similarity"] >= config.similarity_threshold
        )
        if phrase_suspected or confirmed:
            page_results.append(
                {
                    "page_url": page.get("final_url") or page.get("requested_url"),
                    "status": "confirmed_template_match" if confirmed else "suspected",
                    "phrase_suspected": phrase_suspected,
                    "baseline_text_similarity": comparison["text_similarity"],
                    "baseline_title_similarity": comparison["title_similarity"],
                    "combined_similarity": comparison["combined_similarity"],
                    "template_fingerprint_match": comparison["template_fingerprint_match"],
                    "content_fingerprint_match": comparison["content_fingerprint_match"],
                    "soft_404_indicators": signals.get("soft_404_indicators") or [],
                }
            )

    confirmed_count = sum(1 for page in page_results if page["status"] == "confirmed_template_match")
    return {
        "schema_version": "1.0",
        "status": "completed",
        "baseline": {
            "requested_url": missing_url,
            "final_url": str(response.url),
            "http_status_code": response.status_code,
            "content_type": content_type,
            "redirect_chain": redirects,
            "soft_response_suspected": baseline_is_soft,
            "missing_page_signature_present": baseline_has_missing_signature,
            "soft_404_indicators": baseline_signals.get("soft_404_indicators") or [],
            "title": baseline_signals.get("title"),
            "text_sample": baseline_text[:1000],
        },
        "pages": page_results,
        "summary": {
            "confirmed_count": confirmed_count,
            "suspected_count": len(page_results) - confirmed_count,
            "baseline_returned_success_status": response.status_code < 400,
            "similarity_threshold": config.similarity_threshold,
            "note": (
                "Confirmed soft-404 evidence requires a successful same-host missing-path response "
                "with an explicit missing-page signature plus a strong candidate-page match. "
                "Phrase-only detections remain suspected and are not compliance failures."
            ),
        },
    }
