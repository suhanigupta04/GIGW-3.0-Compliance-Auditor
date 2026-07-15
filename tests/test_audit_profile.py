from app.core.audit_profile import DEFAULT_AUDIT_PROFILE_ID, get_audit_profile
from app.core.enums import AuditMode
from app.crawler.rendered_evidence import RenderConfig
from app.crawler.site_crawler import CrawlConfig
from app.documents.fetcher import DocumentFetchConfig
from app.security.tls import PassiveSecurityConfig


def test_default_audit_profile_is_complete() -> None:
    profile = get_audit_profile(DEFAULT_AUDIT_PROFILE_ID)

    assert profile.profile_id == "complete"
    assert profile.label == "Complete GIGW audit"
    assert profile.crawl_max_pages >= 100
    assert profile.crawl_max_depth >= 3
    assert profile.render_max_pages >= 8
    assert profile.render_max_total_seconds > 0
    assert profile.render_browser_engines == ("chromium", "firefox", "webkit")
    assert profile.render_cross_browser_pages == 1
    assert profile.document_max_documents >= 25
    assert profile.persist_html_snapshots is True
    assert profile.capture_screenshots is True


def test_audit_profile_builds_runtime_configs() -> None:
    profile = get_audit_profile()

    crawl_config = profile.crawl_config(AuditMode.READINESS)
    render_config = profile.render_config(AuditMode.READINESS)
    document_config = profile.document_fetch_config(AuditMode.READINESS)
    security_config = profile.security_config(AuditMode.READINESS)

    assert isinstance(crawl_config, CrawlConfig)
    assert isinstance(render_config, RenderConfig)
    assert isinstance(document_config, DocumentFetchConfig)
    assert isinstance(security_config, PassiveSecurityConfig)
    assert crawl_config.store_html is True
    assert render_config.capture_screenshot is True
    assert render_config.browser_engine == "chromium"
    assert document_config.max_documents == profile.document_max_documents
    assert security_config.timeout_seconds == profile.tls_timeout_seconds


def test_complete_audit_profile_accepts_environment_limit_overrides(monkeypatch) -> None:
    monkeypatch.setenv("GIGW_AUDITOR_CRAWL_MAX_PAGES", "250")
    monkeypatch.setenv("GIGW_AUDITOR_CRAWL_MAX_DEPTH", "4")
    monkeypatch.setenv("GIGW_AUDITOR_CRAWL_MAX_SECONDS", "900")
    monkeypatch.setenv("GIGW_AUDITOR_CRAWL_REQUEST_DELAY_SECONDS", "0.1")
    monkeypatch.setenv("GIGW_AUDITOR_RENDER_MAX_PAGES", "30")
    monkeypatch.setenv("GIGW_AUDITOR_RENDER_MAX_TOTAL_SECONDS", "240")
    monkeypatch.setenv("GIGW_AUDITOR_RENDER_CROSS_BROWSER_PAGES", "7")
    monkeypatch.setenv("GIGW_AUDITOR_DOCUMENT_MAX_DOCUMENTS", "40")
    monkeypatch.setenv("GIGW_AUDITOR_LINK_CHECK_MAX_LINKS", "750")

    profile = get_audit_profile()

    assert profile.profile_id == "complete"
    assert profile.crawl_max_pages == 250
    assert profile.crawl_max_depth == 4
    assert profile.crawl_max_seconds == 900.0
    assert profile.crawl_request_delay_seconds == 0.1
    assert profile.render_max_pages == 30
    assert profile.render_max_total_seconds == 240.0
    assert profile.render_cross_browser_pages == 7
    assert profile.document_max_documents == 40
    assert profile.link_check_max_links == 750


def test_complete_audit_profile_keeps_discovered_url_limit_above_page_limit(monkeypatch) -> None:
    monkeypatch.setenv("GIGW_AUDITOR_CRAWL_MAX_PAGES", "2500")

    profile = get_audit_profile()

    assert profile.crawl_max_pages == 2500
    assert profile.crawl_max_discovered_urls == 2500


def test_unknown_audit_profile_is_rejected() -> None:
    try:
        get_audit_profile("thin")
    except ValueError as error:
        assert "Only the complete audit profile" in str(error)
    else:
        raise AssertionError("Unknown audit profile should be rejected.")
