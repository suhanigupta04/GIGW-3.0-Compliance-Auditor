import httpx

from app.core.enums import AuditMode
from app.crawler.evidence_extractor import extract_html_signals
from app.crawler.page_fingerprint import fingerprint_page
from app.crawler.soft_404 import Soft404Config, probe_soft_404s


def _page(url: str, html: str) -> dict:
    signals = extract_html_signals(html)
    signals["page_fingerprint"] = fingerprint_page(url, signals).to_dict()
    return {
        "status": "completed",
        "requested_url": url,
        "final_url": url,
        "signals": signals,
    }


def _config() -> Soft404Config:
    return Soft404Config(
        audit_mode=AuditMode.READINESS,
        validate_public_dns=False,
    )


def test_real_404_response_does_not_confirm_soft_404() -> None:
    crawl = {
        "requested_url": "https://example.gov.in/",
        "pages": [_page("https://example.gov.in/notice", "<title>Notice</title><p>Page not found in the archive.</p>")],
    }
    result = probe_soft_404s(
        crawl,
        _config(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                404,
                headers={"content-type": "text/html"},
                text="<title>404 Not Found</title><p>Page not found</p>",
                request=request,
            )
        ),
    )

    assert result["status"] == "completed"
    assert result["summary"]["confirmed_count"] == 0
    assert result["summary"]["suspected_count"] == 1
    assert result["pages"][0]["status"] == "suspected"


def test_matching_success_error_template_confirms_soft_404() -> None:
    missing_html = (
        "<html><head><title>Page Not Found</title></head>"
        "<body><header>Department Portal</header><main><h1>Page not found</h1>"
        "<p>The page you requested could not be found.</p></main><footer>Contact us</footer></body></html>"
    )
    crawl = {
        "requested_url": "https://example.gov.in/",
        "pages": [_page("https://example.gov.in/old-page", missing_html)],
    }
    result = probe_soft_404s(
        crawl,
        _config(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text=missing_html,
                request=request,
            )
        ),
    )

    assert result["baseline"]["missing_page_signature_present"] is True
    assert result["summary"]["confirmed_count"] == 1
    assert result["pages"][0]["status"] == "confirmed_template_match"


def test_phrase_only_candidate_remains_suspected_when_baseline_is_normal_page() -> None:
    crawl = {
        "requested_url": "https://example.gov.in/",
        "pages": [_page("https://example.gov.in/archive", "<title>Archive</title><p>Page not found in this report.</p>")],
    }
    result = probe_soft_404s(
        crawl,
        _config(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text="<title>Department Portal</title><h1>Welcome</h1><p>Citizen services and notices.</p>",
                request=request,
            )
        ),
    )

    assert result["baseline"]["soft_response_suspected"] is False
    assert result["summary"]["confirmed_count"] == 0
    assert result["pages"][0]["status"] == "suspected"


def test_cross_host_baseline_redirect_is_blocked() -> None:
    result = probe_soft_404s(
        {"requested_url": "https://example.gov.in/", "pages": []},
        _config(),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                302,
                headers={"location": "https://outside.example/missing"},
                request=request,
            )
        ),
    )

    assert result["status"] == "unavailable"
    assert "left the audited hostname" in result["baseline"]["error"]


def test_baseline_http_error_is_reported_without_unbound_error() -> None:
    def raise_http_error(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection failed", request=request)

    result = probe_soft_404s(
        {"requested_url": "https://example.gov.in/", "pages": []},
        _config(),
        transport=httpx.MockTransport(raise_http_error),
    )

    assert result["status"] == "unavailable"
    assert result["baseline"]["error"] == "connection failed"
    assert result["summary"]["confirmed_count"] == 0
