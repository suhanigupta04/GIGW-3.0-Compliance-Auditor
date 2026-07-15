import httpx

from app.core.enums import AuditMode
from app.crawler.link_checker import LinkCheckConfig, check_links, merge_link_checks


def _crawl() -> dict:
    return {
        "requested_url": "https://example.gov.in/",
        "pages": [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "signals": {
                    "links": [
                        {"href": "/ok", "text": "Working"},
                        {"href": "/missing", "text": "Missing"},
                        {"href": "https://external.example/report", "text": "External"},
                        {"href": "mailto:info@example.gov.in", "text": "Email"},
                    ]
                },
            }
        ],
    }


def test_link_checker_collects_passive_status_evidence() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/ok"):
            return httpx.Response(200, request=request)
        if str(request.url).endswith("/missing"):
            return httpx.Response(404, request=request)
        if str(request.url).endswith("/report") and request.method == "HEAD":
            return httpx.Response(405, request=request)
        if str(request.url).endswith("/report") and request.method == "GET":
            return httpx.Response(200, request=request)
        return httpx.Response(500, request=request)

    result = check_links(
        _crawl(),
        LinkCheckConfig(
            audit_mode=AuditMode.READINESS,
            validate_public_dns=False,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result["status"] == "completed"
    assert result["summary"]["checked_count"] == 3
    assert result["summary"]["ok_count"] == 2
    assert result["summary"]["broken_count"] == 1
    by_url = {link["url"]: link for link in result["links"]}
    assert by_url["https://example.gov.in/ok"]["status"] == "ok"
    assert by_url["https://example.gov.in/missing"]["status"] == "broken"
    assert by_url["https://external.example/report"]["method"] == "GET"
    assert by_url["https://example.gov.in/ok"]["source_pages"] == ["https://example.gov.in/"]


def test_link_checker_blocks_unsafe_public_urls_before_request() -> None:
    result = check_links(
        {
            "requested_url": "https://example.gov.in/",
            "pages": [
                {
                    "status": "completed",
                    "final_url": "https://example.gov.in/",
                    "signals": {"links": [{"href": "http://localhost/admin", "text": "Local"}]},
                }
            ],
        },
        LinkCheckConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, request=request)),
    )

    assert result["summary"]["checked_count"] == 1
    assert result["summary"]["broken_count"] == 0
    assert result["summary"]["unverified_count"] == 1
    assert result["links"][0]["status"] == "blocked"
    assert "Private" in result["links"][0]["error"]


def test_link_checker_validates_redirect_targets_before_following() -> None:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://localhost/admin"}, request=request)

    result = check_links(
        {
            "requested_url": "https://example.gov.in/",
            "pages": [
                {
                    "status": "completed",
                    "final_url": "https://example.gov.in/",
                    "signals": {"links": [{"href": "/redirect", "text": "Unsafe redirect"}]},
                }
            ],
        },
        LinkCheckConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(handler),
    )

    assert requests == ["https://example.gov.in/redirect"]
    assert result["links"][0]["status"] == "blocked"
    assert "Redirect target blocked" in result["links"][0]["error"]


def test_link_checker_preserves_partial_results_when_cancelled() -> None:
    crawl = {
        "requested_url": "https://example.gov.in/",
        "pages": [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "signals": {
                    "links": [
                        {"href": "/first", "text": "First"},
                        {"href": "/second", "text": "Second"},
                    ]
                },
            }
        ],
    }
    cancel_checks = {"count": 0}

    def should_cancel() -> bool:
        cancel_checks["count"] += 1
        return cancel_checks["count"] >= 2

    result = check_links(
        crawl,
        LinkCheckConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, request=request)),
        should_cancel=should_cancel,
    )

    assert result["status"] == "cancelled"
    assert result["summary"]["target_count"] == 2
    assert result["summary"]["checked_count"] == 1
    assert result["summary"]["remaining_count"] == 1
    assert result["summary"]["stopped_reason"] == "cancel_requested"


def test_link_checker_preserves_redirect_chain() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/ok"):
            return httpx.Response(302, headers={"Location": "/final"}, request=request)
        return httpx.Response(200, request=request)

    result = check_links(
        _crawl(),
        LinkCheckConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(handler),
    )

    redirected = next(link for link in result["links"] if link["url"] == "https://example.gov.in/ok")
    assert redirected["redirect_hop_count"] == 1
    assert redirected["redirect_chain"][0]["to_url"] == "https://example.gov.in/final"


def test_link_checker_merges_acquisition_passes_and_source_pages() -> None:
    merged = merge_link_checks(
        {
            "status": "completed",
            "links": [
                {
                    "url": "https://example.gov.in/shared",
                    "source_pages": ["https://example.gov.in/"],
                    "link_texts": ["Shared"],
                    "status": "ok",
                    "is_internal": True,
                    "broken": False,
                }
            ],
        },
        {
            "status": "completed",
            "links": [
                {
                    "url": "https://example.gov.in/shared",
                    "source_pages": ["https://example.gov.in/spa"],
                    "link_texts": ["Shared route"],
                    "status": "broken",
                    "http_status_code": 404,
                    "is_internal": True,
                    "broken": True,
                }
            ],
        },
    )

    assert merged["summary"]["pass_count"] == 2
    assert merged["summary"]["checked_count"] == 1
    assert merged["summary"]["broken_count"] == 1
    assert merged["links"][0]["observed_statuses"] == ["ok", "broken"]
    assert merged["links"][0]["source_pages"] == [
        "https://example.gov.in/",
        "https://example.gov.in/spa",
    ]


def test_link_checker_discloses_when_discovered_scope_exceeds_limit() -> None:
    crawl = {
        "requested_url": "https://example.gov.in/",
        "pages": [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "signals": {
                    "links": [
                        {"href": "/one", "text": "One"},
                        {"href": "/two", "text": "Two"},
                        {"href": "/three", "text": "Three"},
                    ]
                },
            }
        ],
    }

    result = check_links(
        crawl,
        LinkCheckConfig(
            audit_mode=AuditMode.READINESS,
            max_links=2,
            validate_public_dns=False,
        ),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, request=request)),
    )

    assert result["summary"]["discovered_link_count"] == 3
    assert result["summary"]["target_count"] == 2
    assert result["summary"]["truncated_count"] == 1
    assert result["summary"]["limit_reached"] is True


def test_link_checker_retries_temporary_failure_and_records_attempts() -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, headers={"retry-after": "0"}, request=request)
        return httpx.Response(200, request=request)

    result = check_links(
        {
            "requested_url": "https://example.gov.in/",
            "pages": [
                {
                    "status": "completed",
                    "final_url": "https://example.gov.in/",
                    "signals": {"links": [{"href": "/temporary", "text": "Temporary"}]},
                }
            ],
        },
        LinkCheckConfig(
            audit_mode=AuditMode.READINESS,
            max_retries=1,
            retry_backoff_seconds=0.0,
            validate_public_dns=False,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result["links"][0]["status"] == "ok"
    assert result["links"][0]["fetch_attempt_count"] == 2
    assert result["links"][0]["fetch_attempts"][0]["will_retry"] is True
    assert result["summary"]["retried_link_count"] == 1
