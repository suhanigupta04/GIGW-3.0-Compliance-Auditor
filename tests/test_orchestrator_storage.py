from app.core.enums import AuditMode
from app.crawler.rendered_evidence import RenderConfig
from app.crawler.site_crawler import CrawlConfig, CrawledPage, CrawlResult
from app.pipeline.orchestrator import (
    _build_render_attempt_plan,
    _crawl_result_with_rendered_seed_fallback,
    _is_render_environment_blocked,
    run_audit_for_url,
)
from app.storage.artifacts import AuditArtifactStore
from app.storage.audit_store import AuditStore


def test_render_attempt_plan_samples_secondary_browser_engines() -> None:
    render_targets = [
        {"final_url": "https://example.gov.in/"},
        {"final_url": "https://example.gov.in/about"},
        {"final_url": "https://example.gov.in/contact"},
    ]

    plan = _build_render_attempt_plan(
        render_targets,
        ("chromium", "firefox", "webkit"),
        cross_browser_pages=1,
    )

    assert [(attempt[0]["final_url"], attempt[1]) for attempt in plan] == [
        ("https://example.gov.in/", "chromium"),
        ("https://example.gov.in/about", "chromium"),
        ("https://example.gov.in/contact", "chromium"),
        ("https://example.gov.in/", "firefox"),
        ("https://example.gov.in/", "webkit"),
    ]


def test_render_environment_block_detection_is_specific_to_runtime_failures() -> None:
    assert _is_render_environment_blocked(
        {
            "status": "failed",
            "error": "Page.goto: net::ERR_NETWORK_ACCESS_DENIED",
            "diagnostics": {"browser_launch_attempts": [{"label": "chromium:bundled", "status": "failed"}]},
        }
    ) is True
    assert _is_render_environment_blocked(
        {
            "status": "timeout",
            "error": "Rendered page capture exceeded timeout.",
        }
    ) is False
    assert _is_render_environment_blocked(
        {
            "status": "completed",
            "error": None,
        }
    ) is False


def _failed_seed_crawl_result(url: str = "https://example.gov.in/") -> CrawlResult:
    return CrawlResult(
        requested_url=url,
        audit_mode=AuditMode.READINESS.value,
        status="failed",
        started_at="2026-07-12T00:00:00+00:00",
        completed_at="2026-07-12T00:00:01+00:00",
        seed_policy={"fetch_allowed": True},
        config={"max_pages": 100},
        pages=[
            CrawledPage(
                requested_url=url,
                final_url=url,
                depth=0,
                source="seed",
                status="network_blocked",
                error="Outbound socket permission denied by the local environment.",
            )
        ],
        stop_reason="queue_exhausted",
        discovered_url_count=1,
    )


def test_rendered_seed_fallback_converts_rendered_dom_to_crawl_evidence() -> None:
    recovered = _crawl_result_with_rendered_seed_fallback(
        _failed_seed_crawl_result(),
        {
            "requested_url": "https://example.gov.in/",
            "final_url": "https://example.gov.in/",
            "status": "completed",
            "captured_at": "2026-07-12T00:00:02+00:00",
            "title": "Rendered Example Portal",
            "language": "en",
            "text_sample": "Rendered Example Portal",
            "links": [{"href": "https://example.gov.in/contact", "text": "Contact"}],
            "images": [{"src": "https://example.gov.in/logo.png", "alt": "Logo"}],
            "rendered_signals": {"meta_description": "Example portal."},
            "diagnostics": {"renderer": "chromium"},
        },
        config=CrawlConfig(audit_mode=AuditMode.READINESS),
    )

    completed_pages = recovered.completed_pages()
    assert recovered.status == "partial"
    assert recovered.stop_reason == "rendered_seed_fallback_after_http_failure"
    assert recovered.limits_reached == ["http_crawl_unavailable"]
    assert recovered.config["rendered_seed_fallback"] is True
    assert recovered.config["crawl_recovery"]["original_completed_page_count"] == 0
    assert recovered.config["crawl_recovery"]["original_failed_page_samples"][0]["status"] == "network_blocked"
    assert recovered.config["crawl_recovery"]["recovered_url"] == "https://example.gov.in/"
    assert len(completed_pages) == 1
    assert completed_pages[0].source == "rendered_seed_fallback"
    assert completed_pages[0].signals["title"] == "Rendered Example Portal"
    assert completed_pages[0].signals["links"][0]["text"] == "Contact"


def test_orchestrator_stops_before_processing_when_no_html_can_be_acquired(monkeypatch, tmp_path) -> None:
    def fake_crawl_site(*_args, **_kwargs):
        return _failed_seed_crawl_result()

    class FailedRenderedEvidence:
        def to_dict(self) -> dict:
            return {
                "requested_url": "https://example.gov.in/",
                "final_url": "https://example.gov.in/",
                "status": "failed",
                "error": "Browser could not reach the site.",
            }

    def fake_capture_rendered_page(*_args, **_kwargs):
        return FailedRenderedEvidence()

    def fail_if_processing_engine_runs(*_args, **_kwargs):
        raise AssertionError("processing engine must not run without HTML page evidence")

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr("app.pipeline.orchestrator.capture_rendered_page", fake_capture_rendered_page)
    monkeypatch.setattr("app.pipeline.orchestrator.run_processing_engine", fail_if_processing_engine_runs)

    store = AuditStore(tmp_path / "audits.sqlite3")
    result = run_audit_for_url(
        "https://example.gov.in/",
        audit_mode=AuditMode.READINESS,
        crawl_config=CrawlConfig(audit_mode=AuditMode.READINESS, max_pages=1),
        render_config=RenderConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        audit_store=store,
        artifact_store=AuditArtifactStore(tmp_path / "artifacts"),
    )
    stored = store.get_run(result["audit_id"])
    events = store.list_events(result["audit_id"])

    assert result["status"] == "failed"
    assert result["acquisition_failure"]["completed_page_count"] == 0
    assert result["findings"] == []
    assert stored.status == "failed"
    assert stored.json_report["audit"]["status"] == "failed"
    assert stored.json_report["acquisition_failure"]["completed_page_count"] == 0
    assert stored.json_report["summary"]["report_note"].startswith("The audit stopped before clause processing")
    assert "ai_execution" not in stored.json_report
    assert "audit_engine_ledger" not in stored.json_report
    assert any(event["event_type"] == "rendered_seed_fallback_failed" for event in events)
    assert any(event["event_type"] == "acquisition_failed" for event in events)


def test_rendered_route_progress_does_not_overwrite_primary_crawl_events(monkeypatch, tmp_path) -> None:
    primary_result = CrawlResult(
        requested_url="https://example.gov.in/",
        audit_mode=AuditMode.READINESS.value,
        status="completed",
        started_at="2026-07-12T00:00:00+00:00",
        completed_at="2026-07-12T00:00:01+00:00",
        seed_policy={"fetch_allowed": True},
        config={"max_pages": 100},
        pages=[
            CrawledPage(
                requested_url="https://example.gov.in/",
                final_url="https://example.gov.in/",
                depth=0,
                source="seed",
                status="completed",
                http_status_code=200,
                content_type="text/html",
                signals={"title": "Example Portal", "links": []},
            )
        ],
        stop_reason="queue_exhausted",
        discovered_url_count=1,
    )
    rendered_route_result = CrawlResult(
        requested_url="https://example.gov.in/",
        audit_mode=AuditMode.READINESS.value,
        status="partial",
        started_at="2026-07-12T00:00:02+00:00",
        completed_at="2026-07-12T00:00:03+00:00",
        seed_policy={"fetch_allowed": True},
        config={"max_pages": 25},
        pages=[
            CrawledPage(
                requested_url="https://example.gov.in/rendered-only",
                final_url="https://example.gov.in/rendered-only",
                depth=0,
                source="rendered_link",
                status="completed",
                http_status_code=200,
                content_type="text/html",
                signals={"title": "Rendered route", "links": []},
            )
        ],
        stop_reason="max_pages_reached",
        discovered_url_count=1,
    )

    def fake_crawl_site(*_args, progress_callback=None, supplemental_urls=None, **_kwargs):
        result = rendered_route_result if supplemental_urls else primary_result
        if progress_callback:
            progress_callback(
                "page_crawled",
                {
                    "attempted_pages": len(result.pages),
                    "completed_pages": len(result.completed_pages()),
                    "status": "completed",
                    "source": result.pages[0].source,
                    "max_pages": result.config["max_pages"],
                    "final_url": result.pages[0].final_url,
                },
            )
            progress_callback("checkpoint", {"checkpoint": result.to_dict()})
        return result

    class CompletedRenderedEvidence:
        def to_dict(self) -> dict:
            return {
                "requested_url": "https://example.gov.in/",
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "captured_at": "2026-07-12T00:00:02+00:00",
                "title": "Example Portal",
                "language": "en",
                "links": [{"href": "https://example.gov.in/rendered-only", "text": "Rendered only"}],
                "rendered_signals": {"title": "Example Portal"},
                "diagnostics": {"renderer": "chromium"},
            }

    def fake_build_page(*_crawl_results) -> dict:
        return {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "audit_mode": "readiness",
            "domain_policy_status": "pass",
            "is_https": True,
            "is_gov_in_domain": True,
            "title": "Example Portal",
            "language": "en",
            "all_links": [],
            "site_signals": {"document_inventory": []},
        }

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr(
        "app.pipeline.orchestrator.capture_rendered_page",
        lambda *_args, **_kwargs: CompletedRenderedEvidence(),
    )
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawl", fake_build_page)

    store = AuditStore(tmp_path / "audits.sqlite3")
    result = run_audit_for_url(
        "https://example.gov.in/",
        audit_mode=AuditMode.READINESS,
        crawl_config=CrawlConfig(audit_mode=AuditMode.READINESS, max_pages=100, validate_public_dns=False),
        render_config=RenderConfig(audit_mode=AuditMode.READINESS, max_pages=1, validate_public_dns=False),
        audit_store=store,
        artifact_store=AuditArtifactStore(tmp_path / "artifacts"),
    )

    events = store.list_events(result["audit_id"])
    event_types = [event["event_type"] for event in events]
    stored = store.get_run(result["audit_id"])

    assert "rendered_route_crawl_page_crawled" in event_types
    assert not any(
        event["event_type"] == "crawl_page_crawled"
        and (event.get("metadata") or {}).get("source") == "rendered_link"
        for event in events
    )
    assert stored is not None
    assert stored.crawl is not None
    assert stored.crawl["config"]["max_pages"] == 100
    assert [page["source"] for page in stored.crawl["pages"]] == ["seed", "rendered_link"]
    assert stored.json_report is not None
    assert stored.json_report["summary"]["crawl"]["completed_pages"] == 2


def test_orchestrator_persists_audit_run(monkeypatch, tmp_path) -> None:
    class FakeCrawlResult:
        status = "completed"
        skipped_urls = []
        errors = []

        def completed_pages(self) -> list:
            return [object()]

        def to_dict(self) -> dict:
            return {
                "status": "completed",
                "config": {"max_pages": 1},
                "pages": [{"final_url": "https://example.gov.in/"}],
            }

    def fake_crawl_site(url, config=None, should_cancel=None, progress_callback=None):
        if progress_callback:
            progress_callback(
                "checkpoint",
                {
                    "checkpoint": {
                        "requested_url": url,
                        "status": "running",
                        "stop_reason": "crawl_in_progress",
                        "pages": [],
                        "frontier_urls": [{"url": url, "depth": 0, "source": "seed"}],
                    }
                },
            )
            progress_callback(
                "page_crawled",
                {
                    "requested_url": url,
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "http_status_code": 200,
                    "depth": 0,
                    "source": "seed",
                    "completed_pages": 1,
                    "attempted_pages": 1,
                    "queued_urls": 0,
                    "discovered_urls": 1,
                    "max_pages": 1,
                },
            )
        return FakeCrawlResult()

    def fake_build_page(_crawl_result):
        return {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "audit_mode": "readiness",
            "domain_policy_status": "pass",
            "is_https": True,
            "is_gov_in_domain": True,
            "has_last_updated": True,
            "has_about_link": True,
            "has_contact_link": True,
            "has_feedback_link": True,
            "has_india_gov_reference": True,
            "has_help_link": True,
            "title": "Example Department Portal",
            "language": "en",
            "meta_description": "Example portal.",
            "meta_keywords": "example, government",
            "has_search": True,
            "has_sitemap_link": True,
            "image_count": 1,
            "images_missing_alt": 0,
            "images_empty_alt": 0,
            "has_skip_navigation": True,
            "all_links": [],
            "hindi_content_present": True,
            "url_policy": {"domain_status": "pass"},
            "site_signals": {
                "document_inventory": [
                    {
                        "document_id": "doc_123",
                        "url": "https://example.gov.in/docs/report.pdf",
                        "source_page_url": "https://example.gov.in/",
                        "extension": "pdf",
                        "document_type": "pdf",
                        "link_text": "Annual Report",
                    }
                ]
            },
        }

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawl", fake_build_page)

    store = AuditStore(tmp_path / "audits.sqlite3")
    result = run_audit_for_url(
        "https://example.gov.in/",
        audit_mode=AuditMode.READINESS,
        crawl_config=CrawlConfig(audit_mode=AuditMode.READINESS, max_pages=1),
        audit_store=store,
        artifact_store=AuditArtifactStore(tmp_path / "artifacts"),
    )
    stored = store.get_run(result["audit_id"])
    events = store.list_events(result["audit_id"])

    assert result["status"] == "completed"
    assert result["reports"]["json"]["audit"]["audit_id"] == result["audit_id"]
    assert result["document_evidence_plan"]["summary"]["document_count"] == 1
    assert result["reports"]["json"]["summary"]["documents"]["document_count"] == 1
    assert result["evidence_graph"]["summary"]["evidence_item_count"] > 0
    expected_clause_links = len(
        {
            finding["clause_id"]
            for finding in result["findings"]
            if finding.get("clause_id")
        }
    )
    report_graph = result["reports"]["json"]["evidence_graph"]
    assert report_graph["summary"]["clause_link_count"] >= expected_clause_links
    assert any(
        link.get("clause_id") == "A30"
        for link in report_graph["clause_evidence_links"]
    )
    assert result["artifact_integrity"]["valid"] is True
    assert result["reports"]["json"]["artifact_integrity"]["valid"] is True
    assert result["reports"]["json"]["summary"]["artifacts"]["integrity_valid"] is True
    assert "artifact_integrity" in result["artifact_manifest"]["files"]
    assert "execution_plan" in result["artifact_manifest"]["files"]
    assert "ai_task_plan" in result["artifact_manifest"]["files"]
    assert "ai_task_readiness" in result["artifact_manifest"]["files"]
    assert "ai_execution" in result["artifact_manifest"]["files"]
    assert "ai_layer_readiness" in result["artifact_manifest"]["files"]
    assert "ai_scoring_gate" in result["artifact_manifest"]["files"]
    assert "ai_scoring_gate_validation" in result["artifact_manifest"]["files"]
    assert "ai_review_observations" in result["artifact_manifest"]["files"]
    assert "ai_finding_merge" in result["artifact_manifest"]["files"]
    assert "engine_decision_validation" in result["artifact_manifest"]["files"]
    assert "engine_assessment" in result["artifact_manifest"]["files"]
    assert "audit_engine_ledger" in result["artifact_manifest"]["files"]
    assert "engine_coverage_matrix" in result["artifact_manifest"]["files"]
    assert "clause_execution" in result["artifact_manifest"]["files"]
    assert result["artifact_manifest"]["file_hashes"]["ai_scoring_gate"]
    assert result["artifact_manifest"]["file_hashes"]["ai_scoring_gate_validation"]
    assert result["artifact_manifest"]["file_hashes"]["ai_finding_merge"]
    self_referential_files = {"json_report", "html_report", "artifact_integrity"}
    assert self_referential_files.isdisjoint(result["artifact_manifest"]["file_hashes"])
    assert set(result["artifact_manifest"]["file_hashes"]).issubset(
        set(result["artifact_manifest"]["files"])
    )
    assert result["execution_plan"]["clause_count"] == 88
    assert result["ai_task_plan"]["task_count"] > 0
    assert result["ai_task_readiness"]["task_count"] == result["ai_task_plan"]["task_count"]
    assert result["ai_execution"]["summary"]["accepted_finding_count"] == 0
    assert result["ai_finding_merge"]["merge_status"] == "completed"
    assert result["ai_finding_merge"]["merged_ai_finding_count"] == 0
    assert result["ai_review_observations"]["summary"]["observation_count"] >= 0
    assert result["execution_plan_validation"]["valid"] is True
    assert result["engine_decision_validation"]["finding_count"] == len(result["findings"])
    assert result["engine_assessment"]["summary"]["input_finding_count"] == len(result["findings"])
    assert result["audit_engine_ledger"]["clause_count"] == 88
    assert result["engine_coverage_matrix"]["clause_count"] == 88
    assert result["reports"]["json"]["summary"]["audit_engine_ledger"]["implemented_clause_count"] > 0
    assert result["reports"]["json"]["summary"]["engine_coverage_matrix"]["executor_mapped_clause_count"] > 0
    assert result["clause_execution"]["final_finding_count"] == len(result["findings"])
    assert result["reports"]["json"]["execution_plan_validation"]["valid"] is True
    assert result["reports"]["json"]["ai_task_plan"]["task_count"] == result["ai_task_plan"]["task_count"]
    assert result["reports"]["json"]["summary"]["ai_task_readiness"]["task_count"] == result["ai_task_plan"]["task_count"]
    assert result["reports"]["json"]["ai_execution"]["adapter_id"] == result["ai_execution"]["adapter_id"]
    assert result["reports"]["json"]["ai_finding_merge"]["merge_status"] == "completed"
    assert result["reports"]["json"]["summary"]["ai_review_observations"]["observation_count"] >= 0
    assert stored is not None
    assert stored.status == "completed"
    assert stored.crawl["pages"][0]["final_url"] == "https://example.gov.in/"
    assert any(event["event_type"] == "crawl_page_crawled" for event in events)
    assert any(
        event["event_type"] == "checkpoint_saved"
        and (event.get("metadata") or {}).get("stage") == "primary_crawl_active"
        for event in events
    )


def test_orchestrator_attaches_optional_rendered_evidence(monkeypatch, tmp_path) -> None:
    class FakeCrawlResult:
        status = "completed"
        skipped_urls = []
        errors = []

        def completed_pages(self) -> list:
            return [object()]

        def to_dict(self) -> dict:
            return {
                "status": "completed",
                "config": {"max_pages": 1},
                "pages": [{"final_url": "https://example.gov.in/", "status": "completed"}],
            }

    def fake_crawl_site(
        url,
        config=None,
        should_cancel=None,
        progress_callback=None,
        supplemental_urls=None,
        crawl_seed=True,
    ):
        return FakeCrawlResult()

    def fake_build_page(_crawl_result):
        return {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "audit_mode": "readiness",
            "domain_policy_status": "pass",
            "is_https": True,
            "headers": {"strict-transport-security": "max-age=31536000"},
            "is_gov_in_domain": True,
            "has_last_updated": True,
            "has_about_link": True,
            "has_contact_link": True,
            "has_feedback_link": True,
            "has_india_gov_reference": True,
            "has_help_link": True,
            "title": "Example Department Portal",
            "language": "en",
            "meta_description": "Example portal.",
            "meta_keywords": "example, government",
            "has_search": True,
            "has_sitemap_link": True,
            "image_count": 1,
            "images_missing_alt": 0,
            "images_empty_alt": 0,
            "has_skip_navigation": True,
            "all_links": [],
            "hindi_content_present": True,
            "url_policy": {"domain_status": "pass"},
            "site_signals": {"document_inventory": []},
        }

    class FakeRenderedEvidence:
        def to_dict(self) -> dict:
            return {
                "requested_url": "https://example.gov.in/",
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "language": "en",
                "title": "Rendered Portal",
                "screenshot_path": None,
                "links": [
                    {"href": "https://example.gov.in/contact", "text": "Contact"},
                    {
                        "href": "https://example.gov.in/writereaddata/download?id=123",
                        "text": "Annual Report PDF",
                    },
                ],
                "images": [{"src": "https://example.gov.in/logo.png", "alt": "Logo"}],
                "forms": [{"action": "/search", "unlabeled_control_count": 0}],
                "buttons": [{"text": "Search"}],
                "focusable_elements": [{"tag": "a", "text": "Contact"}],
                "headings": [{"level": 1, "text": "Rendered Portal"}],
                "landmarks": [{"tag": "main", "role": "main"}],
                "console_messages": [],
                "page_errors": [],
                "dom_summary": {"focusable_count": 1, "document_language": "en"},
            }

    def fake_capture_rendered_page(url, render_config):
        return FakeRenderedEvidence()

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawl", fake_build_page)
    monkeypatch.setattr("app.pipeline.orchestrator.capture_rendered_page", fake_capture_rendered_page)

    store = AuditStore(tmp_path / "audits.sqlite3")
    result = run_audit_for_url(
        "https://example.gov.in/",
        audit_mode=AuditMode.READINESS,
        crawl_config=CrawlConfig(audit_mode=AuditMode.READINESS, max_pages=1),
        render_config=RenderConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        audit_store=store,
        artifact_store=AuditArtifactStore(tmp_path / "artifacts"),
    )
    events = store.list_events(result["audit_id"])

    assert result["rendered_evidence"]["status"] == "completed"
    assert result["reports"]["json"]["rendered_evidence"]["title"] == "Rendered Portal"
    assert result["reports"]["json"]["summary"]["rendered_evidence"]["status"] == "completed"
    assert result["reports"]["json"]["summary"]["rendered_evidence"]["focusable_count"] == 1
    assert result["rendered_document_inventory"]["document_count"] == 1
    assert result["document_evidence_plan"]["summary"]["document_count"] == 1
    assert result["document_evidence_plan"]["documents"][0]["extension"] == "pdf"
    assert result["accessibility_analysis"]["summary"]["check_count"] == 8
    assert result["reports"]["json"]["summary"]["accessibility_analysis"]["status"] == "pass"
    assert any(event["event_type"] == "render_started" for event in events)
    assert any(event["event_type"] == "render_finished" for event in events)


def test_orchestrator_attaches_multi_page_rendered_evidence(monkeypatch, tmp_path) -> None:
    class FakeCrawlResult:
        status = "completed"
        skipped_urls = []
        errors = []

        def completed_pages(self) -> list:
            return [object(), object()]

        def to_dict(self) -> dict:
            return {
                "status": "completed",
                "config": {"max_pages": 2},
                "pages": [
                    {
                        "requested_url": "https://example.gov.in/",
                        "final_url": "https://example.gov.in/",
                        "status": "completed",
                        "depth": 0,
                        "source": "seed",
                        "signals": {"page_classification": {"page_types": ["homepage"]}},
                    },
                    {
                        "requested_url": "https://example.gov.in/contact",
                        "final_url": "https://example.gov.in/contact",
                        "status": "completed",
                        "depth": 1,
                        "source": "link",
                        "signals": {"page_classification": {"page_types": ["contact"]}},
                    },
                ],
            }

    def fake_crawl_site(url, config=None, should_cancel=None, progress_callback=None):
        return FakeCrawlResult()

    def fake_build_page(_crawl_result):
        return {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "audit_mode": "readiness",
            "domain_policy_status": "pass",
            "is_https": True,
            "headers": {"strict-transport-security": "max-age=31536000"},
            "is_gov_in_domain": True,
            "has_last_updated": True,
            "has_about_link": True,
            "has_contact_link": True,
            "has_feedback_link": True,
            "has_india_gov_reference": True,
            "has_help_link": True,
            "title": "Example Department Portal",
            "language": "en",
            "meta_description": "Example portal.",
            "meta_keywords": "example, government",
            "has_search": True,
            "has_sitemap_link": True,
            "image_count": 1,
            "images_missing_alt": 0,
            "images_empty_alt": 0,
            "has_skip_navigation": True,
            "all_links": [],
            "hindi_content_present": True,
            "url_policy": {"domain_status": "pass"},
            "site_signals": {"document_inventory": []},
        }

    class FakeRenderedEvidence:
        def __init__(self, url: str, browser_engine: str) -> None:
            self.url = url
            self.browser_engine = browser_engine

        def to_dict(self) -> dict:
            return {
                "requested_url": self.url,
                "final_url": self.url,
                "status": "completed",
                "language": "en",
                "title": f"Rendered {self.url}",
                "screenshot_path": (
                    f"outputs/{self.url.rstrip('/').split('/')[-1] or 'home'}-{self.browser_engine}.png"
                ),
                "links": [],
                "images": [],
                "forms": [],
                "buttons": [],
                "focusable_elements": [],
                "headings": [{"level": 1, "text": "Rendered"}],
                "landmarks": [{"tag": "main", "role": "main"}],
                "console_messages": [],
                "page_errors": [],
                "dom_summary": {"focusable_count": 0, "document_language": "en"},
                "diagnostics": {"renderer": f"playwright.{self.browser_engine}"},
            }

    def fake_capture_rendered_page(url, render_config):
        return FakeRenderedEvidence(url, render_config.browser_engine)

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawl", fake_build_page)
    monkeypatch.setattr("app.pipeline.orchestrator.capture_rendered_page", fake_capture_rendered_page)

    result = run_audit_for_url(
        "https://example.gov.in/",
        audit_mode=AuditMode.READINESS,
        crawl_config=CrawlConfig(audit_mode=AuditMode.READINESS, max_pages=2),
        render_config=RenderConfig(audit_mode=AuditMode.READINESS, max_pages=2, validate_public_dns=False),
        audit_profile={"render_browser_engines": ["chromium", "firefox"]},
        audit_store=AuditStore(tmp_path / "audits.sqlite3"),
        artifact_store=AuditArtifactStore(tmp_path / "artifacts"),
    )

    assert len(result["rendered_pages"]) == 4
    assert result["rendered_pages"][0]["final_url"] == "https://example.gov.in/"
    assert result["rendered_pages"][1]["final_url"] == "https://example.gov.in/contact"
    assert result["rendered_pages"][2]["diagnostics"]["renderer"] == "playwright.firefox"
    assert result["reports"]["json"]["summary"]["rendered_pages"]["page_count"] == 4
    assert result["reports"]["json"]["summary"]["rendered_pages"]["render_attempt_count"] == 4
    assert result["reports"]["json"]["summary"]["rendered_pages"]["unique_completed_page_count"] == 2
    assert result["reports"]["json"]["summary"]["rendered_pages"]["screenshot_count"] == 4
    assert result["reports"]["json"]["summary"]["rendered_pages"]["status_counts"]["completed"] == 4
    assert result["reports"]["json"]["summary"]["rendered_pages"]["browser_engine_status_counts"] == {
        "chromium:completed": 2,
        "firefox:completed": 2,
    }
    assert result["reports"]["json"]["summary"]["evidence_graph"]["evidence_type_counts"]["screenshot"] == 4


def test_orchestrator_persists_cancelled_audit_with_partial_crawl(monkeypatch, tmp_path) -> None:
    class FakeCrawlResult:
        status = "cancelled"
        skipped_urls = []
        errors = []

        def completed_pages(self) -> list:
            return [object()]

        def to_dict(self) -> dict:
            return {
                "status": "cancelled",
                "stop_reason": "cancel_requested",
                "config": {"max_pages": 100},
                "pages": [
                    {
                        "requested_url": "https://example.gov.in/",
                        "final_url": "https://example.gov.in/",
                        "status": "completed",
                        "depth": 0,
                        "source": "seed",
                        "signals": {"title": "Example Portal"},
                    }
                ],
            }

    def fake_crawl_site(url, config=None, should_cancel=None, progress_callback=None):
        return FakeCrawlResult()

    def fake_build_page(_crawl_result):
        return {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "audit_mode": "readiness",
            "domain_policy_status": "pass",
            "is_https": True,
            "headers": {},
            "is_gov_in_domain": True,
            "has_last_updated": False,
            "has_about_link": False,
            "has_contact_link": False,
            "has_feedback_link": False,
            "has_india_gov_reference": False,
            "has_help_link": False,
            "title": "Example Portal",
            "language": "en",
            "meta_description": "",
            "meta_keywords": "",
            "has_search": False,
            "has_sitemap_link": False,
            "image_count": 0,
            "images_missing_alt": 0,
            "images_empty_alt": 0,
            "has_skip_navigation": False,
            "all_links": [],
            "hindi_content_present": False,
            "url_policy": {"domain_status": "pass"},
            "site_signals": {"document_inventory": []},
        }

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawl", fake_build_page)

    store = AuditStore(tmp_path / "audits.sqlite3")
    result = run_audit_for_url(
        "https://example.gov.in/",
        audit_mode=AuditMode.READINESS,
        crawl_config=CrawlConfig(audit_mode=AuditMode.READINESS, max_pages=1),
        audit_store=store,
        artifact_store=AuditArtifactStore(tmp_path / "artifacts"),
    )
    stored = store.get_run(result["audit_id"])

    assert result["status"] == "cancelled"
    assert result["crawl"]["stop_reason"] == "cancel_requested"
    assert result["reports"]["json"]["audit"]["status"] == "cancelled"
    assert stored is not None
    assert stored.status == "cancelled"


def test_orchestrator_acquires_explicit_unresolved_language_target(monkeypatch) -> None:
    calls: list[dict] = []

    class FakeCrawlResult:
        status = "completed"
        skipped_urls = []
        errors = []

        def __init__(self, language_pass: bool = False) -> None:
            self.language_pass = language_pass
            self.pages = []

        def completed_pages(self) -> list:
            return [object()]

        def to_dict(self) -> dict:
            if self.language_pass:
                return {
                    "status": "completed",
                    "pages": [
                        {
                            "status": "completed",
                            "final_url": "https://example.gov.in/hi",
                            "signals": {"language": "hi", "language_links": []},
                        }
                    ],
                }
            return {
                "status": "completed",
                "pages": [
                    {
                        "status": "completed",
                        "final_url": "https://example.gov.in/",
                        "signals": {
                            "language": "en",
                            "language_links": [{"href": "/hi", "hreflang": "hi"}],
                        },
                    }
                ],
            }

    def fake_crawl_site(
        url,
        config=None,
        should_cancel=None,
        progress_callback=None,
        supplemental_urls=None,
        supplemental_source="rendered_link",
        crawl_seed=True,
        excluded_urls=None,
    ):
        calls.append(
            {
                "supplemental_urls": supplemental_urls,
                "supplemental_source": supplemental_source,
                "crawl_seed": crawl_seed,
                "excluded_urls": excluded_urls,
            }
        )
        return FakeCrawlResult(language_pass=not crawl_seed)

    def page_data(*_crawl_results):
        return {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "audit_mode": "readiness",
            "domain_policy_status": "pass",
            "is_https": True,
            "is_gov_in_domain": True,
            "title": "Portal",
            "language": "en",
            "all_links": [],
            "site_signals": {"document_inventory": []},
        }

    monkeypatch.setattr("app.pipeline.orchestrator.crawl_site", fake_crawl_site)
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawl", page_data)
    monkeypatch.setattr("app.pipeline.orchestrator.build_audit_page_from_crawls", page_data)

    result = run_audit_for_url(
        "https://example.gov.in/",
        crawl_config=CrawlConfig(
            audit_mode=AuditMode.READINESS,
            max_pages=10,
            validate_public_dns=False,
        ),
        persist=False,
    )

    assert len(calls) == 2
    assert calls[1]["supplemental_urls"] == ["https://example.gov.in/hi"]
    assert calls[1]["supplemental_source"] == "language_link"
    assert calls[1]["crawl_seed"] is False
    assert result["multilingual_pair_manifest"]["summary"]["completed_pair_count"] == 1
    assert result["reports"]["json"]["summary"]["language_target_crawl"]["completed_pages"] == 1
