from app.core.enums import AuditMode
from app.crawler.site_crawler import CrawlConfig, CrawlResult, CrawledPage
from app.pipeline.crawl_resume import resume_persisted_crawl
from app.storage.audit_store import AuditStore


def _crawl_result(
    *,
    pages: list[CrawledPage],
    frontier_urls: list[dict],
    stop_reason: str,
    status: str = "partial",
) -> CrawlResult:
    return CrawlResult(
        requested_url="https://example.gov.in/",
        audit_mode=AuditMode.READINESS.value,
        status=status,
        started_at="2026-06-12T00:00:00+00:00",
        completed_at="2026-06-12T00:01:00+00:00",
        seed_policy={"fetch_allowed": True},
        pages=pages,
        frontier_url_count=len(frontier_urls),
        frontier_urls=frontier_urls,
        stop_reason=stop_reason,
        crawl_duration_seconds=1.0,
    )


def test_crawl_result_round_trips_resume_state() -> None:
    original = _crawl_result(
        pages=[
            CrawledPage(
                requested_url="https://example.gov.in/",
                final_url="https://example.gov.in/",
                depth=0,
                source="seed",
            )
        ],
        frontier_urls=[
            {
                "url": "https://example.gov.in/contact",
                "depth": 1,
                "source": "link",
                "parent_url": "https://example.gov.in/",
            }
        ],
        stop_reason="cancel_requested",
        status="cancelled",
    )

    restored = CrawlResult.from_dict(original.to_dict())

    assert restored.to_dict() == original.to_dict()


def test_resume_persisted_crawl_merges_and_saves_checkpoint(monkeypatch, tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in/", AuditMode.READINESS.value)
    previous = _crawl_result(
        pages=[
            CrawledPage(
                requested_url="https://example.gov.in/",
                final_url="https://example.gov.in/",
                depth=0,
                source="seed",
            )
        ],
        frontier_urls=[
            {
                "url": "https://example.gov.in/contact",
                "depth": 1,
                "source": "link",
                "parent_url": "https://example.gov.in/",
            }
        ],
        stop_reason="cancel_requested",
        status="cancelled",
    )
    store.save_checkpoint(
        audit_id,
        crawl=previous.to_dict(),
        status="cancel_requested",
        stage="primary_crawl",
    )
    resumed = _crawl_result(
        pages=[
            CrawledPage(
                requested_url="https://example.gov.in/contact",
                final_url="https://example.gov.in/contact",
                depth=1,
                source="link",
            )
        ],
        frontier_urls=[],
        stop_reason="queue_exhausted",
        status="completed",
    )
    monkeypatch.setattr("app.pipeline.crawl_resume.resume_crawl_site", lambda *_args, **_kwargs: resumed)

    combined = resume_persisted_crawl(
        audit_id,
        CrawlConfig(validate_public_dns=False),
        audit_store=store,
    )
    stored = store.get_run(audit_id)
    events = store.list_events(audit_id)

    assert {page.final_url for page in combined.pages} == {
        "https://example.gov.in/",
        "https://example.gov.in/contact",
    }
    assert combined.frontier_url_count == 0
    assert stored is not None
    assert len(stored.crawl["pages"]) == 2
    assert any(event["event_type"] == "crawl_resume_started" for event in events)
    assert any(event["event_type"] == "crawl_resume_finished" for event in events)
