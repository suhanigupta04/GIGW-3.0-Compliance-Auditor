import httpx

from app.core.enums import AuditMode
from app.crawler.site_crawler import (
    CrawlConfig,
    aggregate_site_signals,
    build_audit_page_from_crawl,
    build_audit_page_from_crawls,
    crawl_site,
    resume_crawl_site,
)
from app.scanners.gigw_scanner import run_full_audit


def _transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: *\nAllow: /\nSitemap: https://example.gov.in/sitemap.xml\n",
                headers={"content-type": "text/plain"},
            )
        if path == "/sitemap.xml":
            return httpx.Response(
                200,
                text=(
                    "<?xml version='1.0' encoding='UTF-8'?>"
                    "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
                    "<url><loc>https://example.gov.in/contact</loc></url>"
                    "</urlset>"
                ),
                headers={"content-type": "application/xml"},
            )
        if path == "/":
            return httpx.Response(
                200,
                text="""
                <html lang="en">
                  <head><title>Example Department</title><meta name="description" content="Portal"></head>
                  <body>
                    <header>Example Department</header>
                    <nav>
                      <a href="#main">Skip to main content</a>
                      <a href="/about">About Us</a>
                      <a href="/contact">Contact</a>
                      <a href="/publications">Publications</a>
                      <a href="/hi" hreflang="hi">हिन्दी</a>
                      <a href="/privacy-policy">Privacy Policy</a>
                      <a href="https://www.youtube.com/exampledept">YouTube</a>
                      <a href="https://external.example/">External</a>
                    </nav>
                    <main id="main"><h1>Example Department</h1><img src="/logo.png" alt="Logo"></main>
                    <footer>Footer content</footer>
                  </body>
                </html>
                """,
                headers={"content-type": "text/html; charset=utf-8"},
            )
        if path == "/about":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>About</title></head><body>Last updated 1 June 2026</body></html>",
                headers={"content-type": "text/html"},
            )
        if path == "/contact":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>Contact</title></head><body>Contact us at info@example.gov.in or 011-23456789</body></html>",
                headers={"content-type": "text/html"},
            )
        if path == "/publications":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>Publications</title></head><body><a href='/docs/report.pdf'>Annual Report PDF 2 MB Download and view with PDF reader</a></body></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    return httpx.MockTransport(handler)


def test_crawl_site_collects_seed_sitemap_and_internal_pages() -> None:
    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=3,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=_transport(),
    )

    completed_urls = {page.final_url for page in result.completed_pages()}

    assert result.status == "partial"
    assert result.stop_reason == "max_pages_reached"
    assert result.frontier_url_count > 0
    assert len(result.frontier_urls) == result.frontier_url_count
    assert all({"url", "depth", "source", "parent_url"} <= set(item) for item in result.frontier_urls)
    assert result.to_dict()["frontier_urls"] == result.frontier_urls
    assert "max_pages" in result.limits_reached
    assert result.to_dict()["page_status_counts"]["completed"] == 3
    assert "https://example.gov.in/" in completed_urls
    assert "https://example.gov.in/about" in completed_urls
    assert "https://example.gov.in/contact" in completed_urls
    assert result.robots["status"] == "loaded"
    assert result.robots["raw_text_sample"].startswith("User-agent:")
    assert result.sitemap_urls == ["https://example.gov.in/contact"]
    assert any("outside the allowed same-host" in skipped.reason for skipped in result.skipped_urls)
    assert any(skipped.reason_code == "off_domain" for skipped in result.skipped_urls)
    assert all(page.response_time_ms is not None for page in result.pages)
    assert all("redirect_hop_count" in page.to_dict() for page in result.pages)


def test_crawl_site_reports_socket_permission_denied_as_environment_block() -> None:
    def blocked_handler(request: httpx.Request) -> httpx.Response:
        raise PermissionError(
            10013,
            "An attempt was made to access a socket in a way forbidden by its access permissions",
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            include_sitemap=False,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(blocked_handler),
    )

    assert result.status == "failed"
    assert result.pages[0].status == "network_blocked"
    assert "blocked" in result.pages[0].error
    assert "outbound network socket" in result.pages[0].error


def test_crawl_site_prioritizes_declared_alternate_language_routes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, request=request)
        if request.url.path == "/":
            return httpx.Response(
                200,
                text=(
                    '<html lang="en"><head>'
                    '<link rel="alternate" hreflang="bn" href="/bn">'
                    '</head><body><a href="/ordinary">Ordinary</a></body></html>'
                ),
                headers={"content-type": "text/html"},
                request=request,
            )
        return httpx.Response(
            200,
            text=f"<html><body>{request.url.path}</body></html>",
            headers={"content-type": "text/html"},
            request=request,
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=2,
            max_depth=1,
            checkpoint_interval_pages=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    completed_urls = [page.final_url for page in result.completed_pages()]
    assert completed_urls == ["https://example.gov.in/", "https://example.gov.in/bn"]
    assert any(item["url"] == "https://example.gov.in/ordinary" for item in result.frontier_urls)


def test_resume_crawl_site_continues_frontier_without_recrawling_completed_pages() -> None:
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, request=request)
        if request.url.path == "/":
            return httpx.Response(
                200,
                text='<html><a href="/about">About</a><a href="/contact">Contact</a></html>',
                headers={"content-type": "text/html"},
                request=request,
            )
        return httpx.Response(
            200,
            text=f"<html><body>{request.url.path}</body></html>",
            headers={"content-type": "text/html"},
            request=request,
        )

    transport = httpx.MockTransport(handler)
    primary = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            max_pages=1,
            max_depth=1,
            include_sitemap=False,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=transport,
    )
    requested_paths.clear()

    resumed = resume_crawl_site(
        primary,
        CrawlConfig(
            max_pages=2,
            max_depth=1,
            include_sitemap=False,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=transport,
    )

    assert "/" not in requested_paths
    assert {page.final_url for page in resumed.completed_pages()} == {
        "https://example.gov.in/about",
        "https://example.gov.in/contact",
    }
    assert resumed.config["initial_frontier_count"] == 2
    assert resumed.config["excluded_url_count"] == 1


def test_crawl_site_traverses_bounded_sitemap_indexes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404, request=request)
        if request.url.path == "/sitemap.xml":
            return httpx.Response(
                200,
                text=(
                    "<sitemapindex xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
                    "<sitemap><loc>https://example.gov.in/content-sitemap.xml</loc></sitemap>"
                    "</sitemapindex>"
                ),
                request=request,
            )
        if request.url.path == "/content-sitemap.xml":
            return httpx.Response(
                200,
                text=(
                    "<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
                    "<url><loc>https://example.gov.in/from-index</loc></url>"
                    "</urlset>"
                ),
                request=request,
            )
        return httpx.Response(
            200,
            text="<html><body><main>Page</main></body></html>",
            headers={"content-type": "text/html"},
            request=request,
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=2,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.sitemap_urls == ["https://example.gov.in/from-index"]
    assert len(result.sitemap_manifest["sitemap_files"]) == 2
    assert result.sitemap_manifest["sitemap_files"][0]["sitemap_type"] == "index"
    assert result.sitemap_manifest["sitemap_files"][1]["sitemap_type"] == "urlset"
    assert result.sitemap_manifest["crawled_sitemap_url_count"] == 1
    assert result.sitemap_manifest["crawl_coverage_percent"] == 100.0


def test_build_audit_page_from_crawl_aggregates_site_signals() -> None:
    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=4,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=_transport(),
    )

    page_data = build_audit_page_from_crawl(result)

    assert page_data["status"] == "completed"
    assert page_data["has_contact_link"] is True
    assert page_data["has_about_link"] is True
    assert page_data["site_signals"]["crawled_page_count"] == 4
    assert page_data["site_crawl"]["robots"]["status"] == "loaded"
    assert page_data["site_signals"]["page_type_counts"]["homepage"] == 1
    assert "contact" in page_data["site_signals"]["page_type_counts"]
    assert page_data["site_signals"]["document_inventory"][0]["extension"] == "pdf"
    assert page_data["site_signals"]["document_inventory"][0]["url"] == "https://example.gov.in/docs/report.pdf"
    assert page_data["site_signals"]["document_inventory"][0]["source_page_url"] == "https://example.gov.in/publications"
    assert page_data["site_signals"]["document_inventory"][0]["size_text"] == "2 MB"
    assert page_data["site_signals"]["document_inventory"][0]["usage_instruction_present"] is True
    assert page_data["email_count"] == 1
    assert page_data["phone_number_count"] == 1
    assert page_data["social_link_count"] == 1
    assert page_data["language_link_count"] == 1
    assert page_data["policy_link_count"] == 1
    assert page_data["has_header"] is True
    assert page_data["has_footer"] is True
    assert page_data["has_nav"] is True
    assert page_data["has_main_landmark"] is True


def test_build_audit_page_preserves_headers_for_security_scanner() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        return httpx.Response(
            200,
            text="<html lang='en'><head><title>Secure Portal</title></head><body></body></html>",
            headers={
                "content-type": "text/html",
                "strict-transport-security": "max-age=31536000; includeSubDomains",
            },
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            max_depth=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )
    page_data = build_audit_page_from_crawl(result)
    s02 = next(finding for finding in run_full_audit(page_data)["findings"] if finding["clause_id"] == "S02")

    assert page_data["headers"]["strict-transport-security"]
    assert s02["status"] == "pass"


def test_build_audit_page_aggregates_empty_alt_and_under_construction_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="""
                <html lang='en'>
                  <head><title>Portal</title></head>
                  <body>
                    <a href='/placeholder'>Placeholder</a>
                    <img src='/decorative.png' alt=''>
                  </body>
                </html>
                """,
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/placeholder":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>Placeholder</title></head><body>Coming soon</body></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=2,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )
    page_data = build_audit_page_from_crawl(result)
    l08 = next(finding for finding in run_full_audit(page_data)["findings"] if finding["clause_id"] == "L08")

    assert page_data["images_empty_alt"] == 1
    assert page_data["under_construction_indicators"]
    assert l08["status"] == "fail"


def test_crawl_site_stops_when_seed_url_fails_policy() -> None:
    result = crawl_site(
        "file:///secret",
        CrawlConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False, request_delay_seconds=0.0),
        transport=_transport(),
    )

    assert result.status == "failed"
    assert result.pages == []
    assert result.errors


def test_crawl_site_stops_when_dns_resolves_to_private_address() -> None:
    result = crawl_site(
        "https://public-looking.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            dns_resolver=lambda _hostname: ["127.0.0.1"],
            request_delay_seconds=0.0,
        ),
        transport=_transport(),
    )

    assert result.status == "failed"
    assert result.pages == []
    assert result.dns_policy["fetch_allowed"] is False
    assert "private" in result.errors[0]


def test_crawl_site_records_config_and_limits_query_variants() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/sitemap.xml":
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        links = "\n".join(
            f"<a href='/calendar?month={index}'>Month {index}</a>"
            for index in range(10)
        )
        return httpx.Response(
            200,
            text=f"<html lang='en'><head><title>Calendar</title></head><body>{links}</body></html>",
            headers={"content-type": "text/html"},
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=10,
            max_depth=1,
            max_query_variants_per_path=2,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    calendar_pages = [page for page in result.pages if "/calendar" in page.final_url]

    assert result.config["max_query_variants_per_path"] == 2
    assert len(calendar_pages) == 2
    assert any("Query variant limit" in skipped.reason for skipped in result.skipped_urls)
    assert "max_query_variants_per_path" in result.limits_reached
    assert result.status == "partial"


def test_crawl_site_preserves_partial_pages_when_cancel_requested() -> None:
    cancel_checks = {"count": 0}

    def should_cancel() -> bool:
        cancel_checks["count"] += 1
        return cancel_checks["count"] >= 3

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=4,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=_transport(),
        should_cancel=should_cancel,
    )

    assert result.status == "cancelled"
    assert result.stop_reason == "cancel_requested"
    assert len(result.completed_pages()) == 1
    assert result.completed_pages()[0].final_url == "https://example.gov.in/"


def test_crawl_site_classifies_forbidden_seed_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        return httpx.Response(403, text="Forbidden", headers={"content-type": "text/html"})

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            max_depth=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "failed"
    assert result.pages[0].status == "forbidden"
    assert result.pages[0].http_status_code == 403
    assert "denied the crawler request" in result.errors[0]


def test_crawl_site_identifies_as_crawler_by_default() -> None:
    seen_user_agents: list[str] = []
    seen_accept_encoding: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        seen_user_agents.append(request.headers.get("user-agent", ""))
        seen_accept_encoding.append(request.headers.get("accept-encoding", ""))
        return httpx.Response(
            200,
            text="<html lang='en'><head><title>Default Profile</title></head><body></body></html>",
            headers={"content-type": "text/html"},
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            max_depth=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "completed"
    assert result.pages[0].request_profile == "crawler"
    assert "GIGW-AuditAI" in seen_user_agents[0]
    assert seen_accept_encoding[0] == "identity"


def test_crawl_site_retries_forbidden_response_with_browser_profile() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        user_agent = request.headers.get("user-agent", "")
        if "Mozilla/5.0" not in user_agent:
            return httpx.Response(403, text="Forbidden", headers={"content-type": "text/html"})
        return httpx.Response(
            200,
            text="<html lang='en'><head><title>Allowed</title></head><body>Allowed after retry</body></html>",
            headers={"content-type": "text/html"},
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            max_depth=0,
            initial_request_profile="crawler",
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "completed"
    assert result.pages[0].status == "completed"
    assert result.pages[0].request_profile == "browser_compatible"
    assert [attempt["http_status_code"] for attempt in result.pages[0].fetch_attempts] == [403, 200]
    assert result.pages[0].signals["title"] == "Allowed"


def test_crawl_site_retries_temporary_server_failure() -> None:
    request_count = {"page": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        request_count["page"] += 1
        if request_count["page"] == 1:
            return httpx.Response(503, text="Service unavailable", headers={"content-type": "text/html"})
        return httpx.Response(
            200,
            text="<html lang='en'><head><title>Recovered Portal</title></head><body></body></html>",
            headers={"content-type": "text/html"},
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            max_depth=0,
            max_retries=1,
            retry_backoff_seconds=0.0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "completed"
    assert request_count["page"] == 2
    assert [attempt["http_status_code"] for attempt in result.pages[0].fetch_attempts] == [503, 200]
    assert result.pages[0].fetch_attempts[0]["will_retry"] is True
    assert result.pages[0].signals["title"] == "Recovered Portal"


def test_crawl_site_classifies_decoding_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        raise httpx.DecodingError("Error -3 while decompressing data: incorrect header check")

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=1,
            max_depth=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "failed"
    assert result.pages[0].status == "decode_error"
    assert "could not be decoded" in result.pages[0].error
    assert "incorrect header check" in result.errors[0]


def test_crawl_config_rejects_unsafe_bounds() -> None:
    try:
        CrawlConfig(max_pages=0)
    except ValueError as error:
        assert "max_pages" in str(error)
    else:
        raise AssertionError("CrawlConfig should reject max_pages=0")

    try:
        CrawlConfig(max_pages=10, max_discovered_urls=5)
    except ValueError as error:
        assert "max_discovered_urls" in str(error)
    else:
        raise AssertionError("CrawlConfig should reject discovered URL limit below max_pages")

    try:
        CrawlConfig(max_retries=-1)
    except ValueError as error:
        assert "max_retries" in str(error)
    else:
        raise AssertionError("CrawlConfig should reject negative max_retries")


def test_crawl_site_groups_duplicate_content_and_templates() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="""
                <html lang='en'><head><title>Home</title></head>
                <body>
                  <a href='/duplicate-a'>Duplicate A</a>
                  <a href='/duplicate-b'>Duplicate B</a>
                  <a href='/template-only'>Template Only</a>
                  <h1>Home</h1>
                </body></html>
                """,
                headers={"content-type": "text/html"},
            )
        if request.url.path in {"/duplicate-a", "/duplicate-b"}:
            return httpx.Response(
                200,
                text="""
                <html lang='en'><head><title>Same Notice</title></head>
                <body><h1>Same Notice</h1><h2>Details</h2><p>This is the same public notice content.</p></body></html>
                """,
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/template-only":
            return httpx.Response(
                200,
                text="""
                <html lang='en'><head><title>Different Notice</title></head>
                <body><h1>Different Notice</h1><h2>Details</h2><p>This is different notice content.</p></body></html>
                """,
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=4,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )
    page_data = build_audit_page_from_crawl(result)
    site_signals = page_data["site_signals"]

    assert site_signals["duplicate_content_groups"]
    assert site_signals["duplicate_content_groups"][0]["count"] == 2
    assert any(group["count"] >= 3 for group in site_signals["template_groups"])
    assert site_signals["unique_content_fingerprint_count"] == 3


def test_crawl_site_groups_duplicate_document_links() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="""
                <html lang='en'><head><title>Home</title></head>
                <body>
                  <a href='/publications'>Publications</a>
                  <a href='/downloads'>Downloads</a>
                  <h1>Home</h1>
                </body></html>
                """,
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/publications":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>Publications</title></head><body><a href='/docs/report.pdf'>Annual Report</a></body></html>",
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/downloads":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>Downloads</title></head><body><a href='https://example.gov.in/docs/report.pdf'>Report PDF</a></body></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=3,
            max_depth=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )
    page_data = build_audit_page_from_crawl(result)
    duplicate_documents = page_data["site_signals"]["duplicate_document_groups"]

    assert len(page_data["site_signals"]["document_inventory"]) == 2
    assert len(duplicate_documents) == 1
    assert duplicate_documents[0]["count"] == 2


def test_crawl_site_emits_progress_events() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="""
                <html lang='en'><head><title>Home</title></head>
                <body>
                  <a href='/about'>About</a>
                  <h1>Home</h1>
                </body></html>
                """,
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/about":
            return httpx.Response(
                200,
                text="<html lang='en'><head><title>About</title></head><body><h1>About</h1></body></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    events: list[tuple[str, dict]] = []

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=2,
            max_depth=1,
            checkpoint_interval_pages=1,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
        progress_callback=lambda event_type, metadata: events.append((event_type, metadata)),
    )

    page_events = [metadata for event_type, metadata in events if event_type == "page_crawled"]
    checkpoint_events = [metadata for event_type, metadata in events if event_type == "checkpoint"]

    assert result.status == "completed"
    assert [event_type for event_type, _metadata in events][:2] == ["robots_checked", "sitemap_loaded"]
    assert len(page_events) == 2
    assert page_events[-1]["completed_pages"] == 2
    assert page_events[-1]["max_pages"] == 2
    assert len(checkpoint_events) == 2
    assert checkpoint_events[0]["checkpoint"]["stop_reason"] == "crawl_in_progress"
    assert checkpoint_events[0]["checkpoint"]["pages"][0]["html"] is None
    assert checkpoint_events[0]["checkpoint"]["visited_urls"]


def test_crawl_site_fetches_bounded_rendered_route_supplements_without_seed_page() -> None:
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path in {"/spa-a", "/spa-b"}:
            return httpx.Response(
                200,
                text=f"<html lang='en'><title>{request.url.path}</title><h1>{request.url.path}</h1></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=2,
            max_depth=0,
            include_sitemap=False,
            max_sitemap_urls=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
        supplemental_urls=[
            "https://example.gov.in/spa-a",
            "https://example.gov.in/spa-b",
        ],
        crawl_seed=False,
    )

    assert result.status == "completed"
    assert "/" not in requested_paths
    assert [page.source for page in result.pages] == ["rendered_link", "rendered_link"]
    assert {page.final_url for page in result.completed_pages()} == {
        "https://example.gov.in/spa-a",
        "https://example.gov.in/spa-b",
    }
    assert result.config["crawl_seed"] is False
    assert result.config["supplemental_url_count"] == 2


def test_site_aggregation_merges_acquisition_passes_and_preserves_provenance() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="<html lang='en'><title>Home</title><h1>Home</h1></html>",
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/spa-document":
            return httpx.Response(
                200,
                text="<html lang='hi'><title>SPA</title><h1>SPA</h1><a href='/docs/report.pdf'>Report PDF</a></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})

    transport = httpx.MockTransport(handler)
    primary = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            max_pages=1,
            max_depth=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=transport,
    )
    supplemental = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            max_pages=1,
            max_depth=0,
            include_sitemap=False,
            max_sitemap_urls=0,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=transport,
        supplemental_urls=["https://example.gov.in/spa-document"],
        crawl_seed=False,
    )

    signals = aggregate_site_signals(primary, supplemental)

    assert signals["crawled_page_count"] == 2
    assert signals["crawl_source_counts"] == {"seed": 1, "rendered_link": 1}
    assert signals["acquisition_pass_count"] == 2
    assert signals["site_total_document_links"] == 1
    assert set(signals["site_languages"]) == {"en", "hi"}


def test_crawl_records_duplicate_link_skip_reasons_without_downgrading_completeness() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/":
            return httpx.Response(
                200,
                text="<html><a href='/about'>About</a><a href='/contact'>Contact</a></html>",
                headers={"content-type": "text/html"},
            )
        if request.url.path == "/about":
            return httpx.Response(
                200,
                text="<html><a href='/contact'>Contact from about</a></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(200, text="<html><a href='/'>Home</a></html>", headers={"content-type": "text/html"})

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            max_pages=3,
            max_depth=2,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "completed"
    assert any(
        skipped.reason_code in {"already_visited", "already_queued"}
        for skipped in result.skipped_urls
    )


def test_final_scanner_input_includes_supplemental_rendered_route_evidence() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        if request.url.path == "/feedback":
            return httpx.Response(
                200,
                text="<html lang='en'><title>Feedback</title><a href='/feedback-form'>Feedback</a></html>",
                headers={"content-type": "text/html"},
            )
        return httpx.Response(
            200,
            text="<html lang='en'><title>Home</title><main>Home</main></html>",
            headers={"content-type": "text/html"},
        )

    config = CrawlConfig(
        max_pages=1,
        max_depth=0,
        include_sitemap=False,
        validate_public_dns=False,
        request_delay_seconds=0.0,
    )
    transport = httpx.MockTransport(handler)
    primary = crawl_site("https://example.gov.in/", config, transport=transport)
    supplemental = crawl_site(
        "https://example.gov.in/",
        config,
        transport=transport,
        supplemental_urls=["https://example.gov.in/feedback"],
        crawl_seed=False,
    )

    initial_q11 = next(
        finding
        for finding in run_full_audit(build_audit_page_from_crawl(primary))["findings"]
        if finding["clause_id"] == "Q11"
    )
    final_q11 = next(
        finding
        for finding in run_full_audit(build_audit_page_from_crawls(primary, supplemental))["findings"]
        if finding["clause_id"] == "Q11"
    )

    assert initial_q11["status"] == "partial"
    assert final_q11["status"] == "partial"
    assert any(
        location.get("page_url") == "https://example.gov.in/feedback"
        for location in final_q11["evidence_locations"]
    )


def test_crawl_discloses_per_page_link_discovery_truncation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in {"/robots.txt", "/sitemap.xml"}:
            return httpx.Response(404, text="Not found", headers={"content-type": "text/plain"})
        return httpx.Response(
            200,
            text="<html><a href='/one'>One</a><a href='/two'>Two</a><a href='/three'>Three</a></html>",
            headers={"content-type": "text/html"},
        )

    result = crawl_site(
        "https://example.gov.in/",
        CrawlConfig(
            max_pages=5,
            max_depth=1,
            max_links_per_page=1,
            include_sitemap=False,
            validate_public_dns=False,
            request_delay_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result.status == "partial"
    assert "max_links_per_page" in result.limits_reached
    assert result.pages[0].signals["crawl_discovery_link_count"] == 1
    assert result.pages[0].signals["crawl_discovery_omitted_link_count"] == 2
    assert any(skipped.reason_code == "max_links_per_page" for skipped in result.skipped_urls)
