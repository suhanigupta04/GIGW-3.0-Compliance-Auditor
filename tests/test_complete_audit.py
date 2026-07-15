from app.core.enums import AuditMode
from app.crawler.rendered_evidence import RenderConfig
from app.crawler.site_crawler import CrawlConfig
from app.crawler.soft_404 import Soft404Config
from app.documents.fetcher import DocumentFetchConfig
from app.pipeline.complete_audit import run_complete_audit
from app.security.tls import PassiveSecurityConfig


def test_run_complete_audit_builds_all_foundation_configs(monkeypatch) -> None:
    captured = {}

    def fake_run_audit_for_url(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr("app.pipeline.complete_audit.run_audit_for_url", fake_run_audit_for_url)

    result = run_complete_audit(
        "https://example.gov.in/",
        audit_mode=AuditMode.OFFICIAL_PRE_AUDIT,
        persist=False,
        should_cancel=lambda: False,
    )

    assert result["status"] == "completed"
    assert captured["url"] == "https://example.gov.in/"
    assert captured["audit_mode"] == AuditMode.OFFICIAL_PRE_AUDIT
    assert isinstance(captured["crawl_config"], CrawlConfig)
    assert isinstance(captured["render_config"], RenderConfig)
    assert isinstance(captured["document_fetch_config"], DocumentFetchConfig)
    assert isinstance(captured["security_config"], PassiveSecurityConfig)
    assert isinstance(captured["soft_404_config"], Soft404Config)
    assert captured["audit_profile"]["profile_id"] == "complete"
    assert captured["persist"] is False
    assert captured["should_cancel"]() is False


def test_run_complete_audit_does_not_depend_on_profile_security_method(monkeypatch) -> None:
    class StaleProfile:
        tls_timeout_seconds = 7.0

        def crawl_config(self, audit_mode):
            return CrawlConfig(audit_mode=audit_mode)

        def render_config(self, audit_mode):
            return RenderConfig(audit_mode=audit_mode)

        def document_fetch_config(self, audit_mode):
            return DocumentFetchConfig(audit_mode=audit_mode)

        def to_dict(self):
            return {"profile_id": "complete"}

    captured = {}

    def fake_run_audit_for_url(url, **kwargs):
        captured.update(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr("app.pipeline.complete_audit.get_audit_profile", lambda: StaleProfile())
    monkeypatch.setattr("app.pipeline.complete_audit.run_audit_for_url", fake_run_audit_for_url)

    result = run_complete_audit("https://example.gov.in/")

    assert result["status"] == "completed"
    assert isinstance(captured["security_config"], PassiveSecurityConfig)
    assert captured["security_config"].timeout_seconds == 7.0
