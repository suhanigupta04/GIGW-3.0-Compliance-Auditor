from __future__ import annotations

from typing import Callable

from app.crawler.site_crawler import (
    CrawlConfig,
    CrawlResult,
    merge_crawl_results,
    resume_crawl_site,
)
from app.storage.audit_store import AuditStore


def resume_persisted_crawl(
    audit_id: str,
    config: CrawlConfig,
    *,
    audit_store: AuditStore | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> CrawlResult:
    """Resume and persist the crawl phase of an interrupted audit run."""

    store = audit_store or AuditStore()
    stored_run = store.get_run(audit_id)
    if stored_run is None:
        raise KeyError(f"Audit run '{audit_id}' does not exist.")
    if not stored_run.crawl:
        raise ValueError(f"Audit run '{audit_id}' has no persisted crawl checkpoint.")

    previous = CrawlResult.from_dict(stored_run.crawl)
    if not previous.frontier_urls:
        raise ValueError(f"Audit run '{audit_id}' has no remaining crawl frontier.")

    store.record_event(
        audit_id,
        "crawl_resume_started",
        f"Resuming crawl from {len(previous.frontier_urls)} persisted frontier URL(s).",
        {"frontier_url_count": len(previous.frontier_urls)},
    )
    def persist_resume_progress(event_type: str, metadata: dict) -> None:
        if event_type != "checkpoint":
            return
        checkpoint = metadata.get("checkpoint")
        if isinstance(checkpoint, dict):
            store.save_checkpoint(
                audit_id,
                crawl=checkpoint,
                status="running",
                stage="primary_crawl_resume_active",
            )

    resumed = resume_crawl_site(
        previous,
        config=config,
        should_cancel=should_cancel,
        progress_callback=persist_resume_progress,
    )
    combined = merge_crawl_results(previous, resumed)
    store.save_checkpoint(
        audit_id,
        crawl=combined.to_dict(),
        final_url=(combined.completed_pages()[0].final_url if combined.completed_pages() else None),
        status="running" if combined.status != "cancelled" else "cancel_requested",
        stage="primary_crawl_resumed",
    )
    store.record_event(
        audit_id,
        "crawl_resume_finished",
        f"Resumed crawl finished with status '{combined.status}'.",
        {
            "new_page_count": len(resumed.pages),
            "combined_page_count": len(combined.pages),
            "frontier_url_count": combined.frontier_url_count,
            "stop_reason": combined.stop_reason,
        },
    )
    return combined
