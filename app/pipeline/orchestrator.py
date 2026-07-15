from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from time import monotonic
from typing import Callable

from app.accessibility.rendered_analysis import analyze_rendered_accessibility
from app.accessibility.browser_evidence import build_clause_targeted_browser_evidence
from app.ai.adapters import AIAdapter
from app.ai.benchmark_readiness import load_configured_ai_layer_readiness
from app.core.enums import AuditMode
from app.crawler.document_inventory import (
    build_rendered_document_inventory,
    group_duplicate_documents,
    merge_document_inventories,
)
from app.crawler.rendered_evidence import (
    RenderConfig,
    build_rendered_link_discovery_manifest,
    build_render_target_manifest,
    capture_rendered_page,
)
from app.crawler.link_checker import LinkCheckConfig, check_links, merge_link_checks
from app.crawler.site_crawler import (
    CrawlConfig,
    CrawledPage,
    CrawlResult,
    aggregate_site_signals,
    build_audit_page_from_crawl,
    build_audit_page_from_crawls,
    crawl_site,
)
from app.crawler.soft_404 import Soft404Config, probe_soft_404s
from app.documents.evidence_plan import build_document_evidence_plan
from app.documents.fetcher import DocumentFetchConfig, fetch_document_evidence
from app.documents.ocr import check_ocr_readiness
from app.evidence.multilingual_pairs import build_multilingual_pair_manifest
from app.evidence.vlm_manifest import build_vlm_screenshot_manifest
from app.engine.processing_engine import run_processing_engine
from app.knowledge.clauses_loader import get_clause_catalog
from app.reports.html_report import build_html_report
from app.reports.json_report import build_compact_json_report, build_json_report
from app.reports.writer import safe_report_stem, write_reports
from app.security.headers import collect_security_header_evidence
from app.security.tls import PassiveSecurityConfig, collect_tls_metadata
from app.storage.artifacts import (
    AuditArtifactManifest,
    AuditArtifactStore,
    validate_artifact_manifest,
)
from app.scanners.gigw_scanner import run_full_audit
from app.storage.audit_store import AuditStore


def _non_negative_profile_int(audit_profile: dict | None, key: str, default: int) -> int:
    raw_value = (audit_profile or {}).get(key, default)
    try:
        value = int(raw_value)
    except (TypeError, ValueError):
        return default
    return max(value, 0)


def _build_render_attempt_plan(
    render_targets: list[dict],
    browser_engines: tuple[str, ...],
    cross_browser_pages: int,
) -> list[tuple[dict, str]]:
    """Render every target in the primary browser and sample secondary engines.

    The primary browser supplies full rendered evidence for selected pages.
    Secondary browsers are compatibility evidence and are intentionally bounded
    to keep complete audits practical on large government sites.
    """

    if not render_targets or not browser_engines:
        return []
    primary_engine = browser_engines[0]
    attempts: list[tuple[dict, str]] = [(target, primary_engine) for target in render_targets]
    secondary_engines = browser_engines[1:]
    if not secondary_engines:
        return attempts
    secondary_target_count = min(cross_browser_pages, len(render_targets))
    for target in render_targets[:secondary_target_count]:
        for browser_engine in secondary_engines:
            attempts.append((target, browser_engine))
    return attempts


def _is_render_environment_blocked(rendered_evidence: dict) -> bool:
    """Return whether a render failure is caused by local runtime restrictions."""

    if str(rendered_evidence.get("status") or "").lower() not in {"failed", "unavailable"}:
        return False
    error = str(rendered_evidence.get("error") or "")
    diagnostics = rendered_evidence.get("diagnostics") if isinstance(rendered_evidence.get("diagnostics"), dict) else {}
    launch_attempts = diagnostics.get("browser_launch_attempts") if isinstance(diagnostics, dict) else None
    local_block_markers = (
        "ERR_NETWORK_ACCESS_DENIED",
        "spawn EPERM",
        "BrowserType.launch",
        "Executable doesn't exist",
        "Playwright is not installed",
    )
    return bool(launch_attempts) or any(marker in error for marker in local_block_markers)


def _crawl_result_with_rendered_seed_fallback(
    crawl_result: CrawlResult,
    rendered_seed: dict,
    *,
    config: CrawlConfig,
) -> CrawlResult:
    """Return a crawl result recovered from rendered DOM when HTTP fetch failed.

    This is only used after the normal HTTP crawler collected zero completed
    HTML pages. It keeps the original failed HTTP page as evidence and appends a
    completed page derived from Playwright-rendered DOM so the rest of the audit
    engine can work from real page evidence instead of a zero-page shell.
    """

    signals = dict(rendered_seed.get("rendered_signals") or {})
    if rendered_seed.get("title") and not signals.get("title"):
        signals["title"] = rendered_seed["title"]
    if rendered_seed.get("language") and not signals.get("language"):
        signals["language"] = rendered_seed["language"]
    if rendered_seed.get("links") and not signals.get("links"):
        signals["links"] = rendered_seed["links"]
    if rendered_seed.get("images") and not signals.get("all_images"):
        signals["all_images"] = rendered_seed["images"]
        signals["image_count"] = len(rendered_seed["images"])
        signals["images_missing_alt"] = sum(
            1 for image in rendered_seed["images"] if image.get("alt") is None
        )
        signals["images_empty_alt"] = sum(
            1 for image in rendered_seed["images"] if image.get("alt") == ""
        )
    if rendered_seed.get("forms") and not signals.get("forms"):
        signals["forms"] = rendered_seed["forms"]
    if rendered_seed.get("headings") and not signals.get("headings"):
        signals["headings"] = rendered_seed["headings"]

    original_pages = [page.to_dict() for page in crawl_result.pages]
    original_failed_pages = [
        {
            "requested_url": page.get("requested_url"),
            "final_url": page.get("final_url"),
            "status": page.get("status"),
            "http_status_code": page.get("http_status_code"),
            "error": page.get("error"),
            "request_profile": page.get("request_profile"),
        }
        for page in original_pages
        if page.get("status") != "completed"
    ][:10]
    recovery_metadata = {
        "enabled": True,
        "reason": "HTTP crawler collected zero completed HTML pages; browser-rendered seed evidence was used as a recovery path.",
        "original_crawl_status": crawl_result.status,
        "original_stop_reason": crawl_result.stop_reason,
        "original_attempted_page_count": len(crawl_result.pages),
        "original_completed_page_count": len(crawl_result.completed_pages()),
        "original_error_count": len(crawl_result.errors),
        "original_error_samples": crawl_result.errors[:10],
        "original_failed_page_samples": original_failed_pages,
        "recovered_url": str(
            rendered_seed.get("final_url")
            or rendered_seed.get("requested_url")
            or crawl_result.requested_url
        ),
    }

    final_url = str(rendered_seed.get("final_url") or rendered_seed.get("requested_url") or crawl_result.requested_url)
    recovered_page = CrawledPage(
        requested_url=str(rendered_seed.get("requested_url") or crawl_result.requested_url),
        final_url=final_url,
        depth=0,
        source="rendered_seed_fallback",
        status="completed",
        http_status_code=None,
        content_type="text/html; source=rendered-dom",
        response_bytes=len(str(rendered_seed.get("text_sample") or "")),
        fetched_at=str(rendered_seed.get("captured_at") or crawl_result.completed_at),
        headers={},
        signals=signals,
        request_profile=f"playwright.{(rendered_seed.get('diagnostics') or {}).get('renderer', 'browser')}",
        fetch_attempts=[
            {
                "url": final_url,
                "request_profile": "rendered_seed_fallback",
                "reason": "Recovered page evidence from rendered browser DOM after HTTP crawl collected zero HTML pages.",
            }
        ],
    )
    return CrawlResult(
        requested_url=crawl_result.requested_url,
        audit_mode=crawl_result.audit_mode,
        status="partial",
        started_at=crawl_result.started_at,
        completed_at=rendered_seed.get("captured_at") or crawl_result.completed_at,
        seed_policy=crawl_result.seed_policy,
        config={
            **crawl_result.config,
            "rendered_seed_fallback": True,
            "crawl_recovery": recovery_metadata,
        },
        dns_policy=crawl_result.dns_policy,
        pages=[*crawl_result.pages, recovered_page],
        skipped_urls=crawl_result.skipped_urls,
        errors=[
            *crawl_result.errors,
            "HTTP crawler collected zero HTML pages; seed page was recovered from rendered browser DOM.",
        ],
        robots=crawl_result.robots,
        sitemap_urls=crawl_result.sitemap_urls,
        sitemap_manifest=crawl_result.sitemap_manifest,
        discovered_url_count=max(crawl_result.discovered_url_count, 1),
        stop_reason="rendered_seed_fallback_after_http_failure",
        frontier_url_count=crawl_result.frontier_url_count,
        frontier_urls=crawl_result.frontier_urls,
        limits_reached=sorted({*crawl_result.limits_reached, "http_crawl_unavailable"}),
        crawl_duration_seconds=crawl_result.crawl_duration_seconds,
    )


def run_audit_for_url(
    url: str,
    audit_mode: AuditMode = AuditMode.READINESS,
    output_dir: str | Path | None = None,
    crawl_config: CrawlConfig | None = None,
    render_config: RenderConfig | None = None,
    persist: bool = True,
    audit_store: AuditStore | None = None,
    artifact_store: AuditArtifactStore | None = None,
    document_fetch_config: DocumentFetchConfig | None = None,
    security_config: PassiveSecurityConfig | None = None,
    soft_404_config: Soft404Config | None = None,
    audit_profile: dict | None = None,
    audit_id: str | None = None,
    should_cancel: Callable[[], bool] | None = None,
    ai_adapter: AIAdapter | None = None,
) -> dict:
    """Run crawl -> scan -> report for a URL.

    The seed URL remains the gatekeeper: if the input URL is invalid or the seed
    page cannot be fetched, the audit stops. Additional page failures are kept as
    crawl evidence so one weak internal link does not collapse the whole audit.
    """

    store = audit_store or (AuditStore() if persist else None)
    artifacts = artifact_store or (AuditArtifactStore() if persist else None)
    if store and audit_id:
        store.create_run_with_id(audit_id, url, audit_mode.value, status="running")
    elif store:
        audit_id = store.create_run(url, audit_mode.value)
    artifact_manifest = (
        AuditArtifactManifest(
            audit_id=audit_id,
            artifact_root=str(artifacts.run_dir(audit_id)),
        )
        if artifacts and audit_id
        else None
    )
    result: dict = {"url": url, "status": "failed"}
    try:
        def record_stage_started(stage: str, message: str, metadata: dict | None = None) -> float:
            started_at = monotonic()
            if store and audit_id:
                store.record_event(
                    audit_id,
                    f"{stage}_started",
                    message,
                    metadata,
                )
            return started_at

        def record_stage_finished(stage: str, started_at: float, message: str, metadata: dict | None = None) -> None:
            if not store or not audit_id:
                return
            payload = dict(metadata or {})
            payload["duration_seconds"] = round(monotonic() - started_at, 3)
            store.record_event(
                audit_id,
                f"{stage}_finished",
                message,
                payload,
            )

        if store and audit_id:
            store.record_event(audit_id, "crawl_started", "Crawler started.")

        effective_crawl_config = crawl_config or CrawlConfig(audit_mode=audit_mode, store_html=bool(artifact_manifest))

        def record_crawl_progress(
            event_type: str,
            metadata: dict,
            *,
            event_prefix: str = "crawl",
            checkpoint_stage: str | None = "primary_crawl_active",
            save_checkpoint: bool = True,
        ) -> None:
            if not store or not audit_id:
                return
            if event_type == "checkpoint":
                checkpoint = metadata.get("checkpoint")
                if save_checkpoint and checkpoint_stage and isinstance(checkpoint, dict):
                    store.save_checkpoint(
                        audit_id,
                        crawl=checkpoint,
                        status="running",
                        stage=checkpoint_stage,
                    )
                return
            if event_type == "page_crawled":
                message = (
                    f"Crawled {metadata.get('attempted_pages')} page(s); "
                    f"latest status: {metadata.get('status')}."
                )
            elif event_type == "robots_checked":
                message = f"Robots policy checked: {metadata.get('status')}."
            elif event_type == "sitemap_loaded":
                message = f"Sitemap discovery loaded {metadata.get('sitemap_url_count', 0)} URL(s)."
            elif event_type == "crawl_limit_reached":
                message = f"Crawl stopped because {metadata.get('stop_reason')}."
            else:
                message = event_type.replace("_", " ").capitalize()
            store.record_event(audit_id, f"{event_prefix}_{event_type}", message, metadata)

        def record_rendered_route_crawl_progress(event_type: str, metadata: dict) -> None:
            record_crawl_progress(
                event_type,
                metadata,
                event_prefix="rendered_route_crawl",
                checkpoint_stage=None,
                save_checkpoint=False,
            )

        crawl_result = crawl_site(
            url,
            config=effective_crawl_config,
            should_cancel=should_cancel,
            progress_callback=record_crawl_progress if store and audit_id else None,
        )
        if artifact_manifest and artifacts and audit_id:
            text_snapshots = artifacts.write_crawl_text_snapshots(audit_id, crawl_result)
            artifact_manifest.text_snapshots.extend(text_snapshots)
            html_snapshots = artifacts.write_crawl_html_snapshots(audit_id, crawl_result)
            artifact_manifest.html_snapshots.extend(html_snapshots)
            if store:
                store.record_event(
                    audit_id,
                    "crawl_artifacts_saved",
                    f"Saved {len(html_snapshots)} HTML snapshot(s) and {len(text_snapshots)} text snapshot(s).",
                    {"html_snapshot_count": len(html_snapshots), "text_snapshot_count": len(text_snapshots)},
                )
        if store and audit_id:
            crawl_checkpoint = crawl_result.to_dict()
            checkpoint_completed_pages = [
                page
                for page in (crawl_checkpoint.get("pages") or [])
                if isinstance(page, dict) and page.get("status", "completed") == "completed"
            ]
            store.record_event(
                audit_id,
                "crawl_finished",
                f"Crawler finished with status '{crawl_result.status}'.",
                {
                    "completed_pages": len(crawl_result.completed_pages()),
                    "skipped_urls": len(crawl_result.skipped_urls),
                    "errors": len(crawl_result.errors),
                },
            )
            store.save_checkpoint(
                audit_id,
                crawl=crawl_checkpoint,
                final_url=(
                    checkpoint_completed_pages[0].get("final_url")
                    if checkpoint_completed_pages
                    else None
                ),
                status="running" if crawl_result.status != "cancelled" else "cancel_requested",
                stage="primary_crawl",
            )
        if not crawl_result.completed_pages() and render_config and result.get("status") != "cancelled":
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "rendered_seed_fallback_started",
                    "HTTP crawl collected zero HTML pages; rendered browser seed fallback started.",
                    {
                        "requested_url": url,
                        "crawl_status": crawl_result.status,
                        "page_status_counts": crawl_result.to_dict().get("page_status_counts"),
                    },
                )
            fallback_render_config = render_config
            if artifact_manifest and artifacts and audit_id and fallback_render_config.screenshot_dir is None:
                fallback_render_config = replace(
                    fallback_render_config,
                    screenshot_dir=artifacts.screenshot_dir(audit_id),
                    capture_screenshot=True,
                )
            rendered_seed = capture_rendered_page(url, fallback_render_config).to_dict()
            if rendered_seed.get("status") == "completed":
                crawl_result = _crawl_result_with_rendered_seed_fallback(
                    crawl_result,
                    rendered_seed,
                    config=effective_crawl_config,
                )
                if artifact_manifest and artifacts:
                    artifact_manifest.screenshots.extend(artifacts.collect_screenshots([rendered_seed]))
                if store and audit_id:
                    recovered_crawl = crawl_result.to_dict()
                    store.record_event(
                        audit_id,
                        "rendered_seed_fallback_finished",
                        "Rendered browser seed fallback recovered one HTML page.",
                        {
                            "status": rendered_seed.get("status"),
                            "final_url": rendered_seed.get("final_url"),
                            "title": rendered_seed.get("title"),
                            "link_count": len(rendered_seed.get("links") or []),
                            "image_count": len(rendered_seed.get("images") or []),
                        },
                    )
                    store.save_checkpoint(
                        audit_id,
                        crawl=recovered_crawl,
                        final_url=rendered_seed.get("final_url") or url,
                        status="running",
                        stage="rendered_seed_fallback",
                    )
            elif store and audit_id:
                store.record_event(
                    audit_id,
                    "rendered_seed_fallback_failed",
                    "Rendered browser seed fallback could not recover HTML page evidence.",
                    {
                        "status": rendered_seed.get("status"),
                        "error": rendered_seed.get("error"),
                    },
                )
        page_data = build_audit_page_from_crawl(crawl_result)
        result = run_full_audit(page_data)
        supplemental_crawl_results = []
        audit_cancelled = crawl_result.status == "cancelled" or bool(should_cancel and should_cancel())

        def mark_audit_cancelled() -> None:
            nonlocal audit_cancelled
            audit_cancelled = True
            result["status"] = "cancelled"
            result["error"] = "Audit cancellation was requested. Partial crawl evidence was preserved."

        def refresh_cancellation_state() -> bool:
            if audit_cancelled or bool(should_cancel and should_cancel()):
                mark_audit_cancelled()
                return True
            return False

        if audit_cancelled:
            mark_audit_cancelled()
        if audit_id:
            result["audit_id"] = audit_id
        result["audit_mode"] = audit_mode.value
        if audit_profile:
            result["audit_profile"] = audit_profile
        result["clause_catalog"] = get_clause_catalog().metadata
        result["crawl"] = crawl_result.to_dict()
        result["security_evidence"] = {
            "schema_version": "1.0",
            "headers": collect_security_header_evidence(result.get("crawl")),
        }
        if result.get("status") == "failed" and not crawl_result.completed_pages():
            result["error"] = result.get("error") or "No HTML pages could be crawled."
            result["acquisition_failure"] = {
                "reason": result["error"],
                "completed_page_count": 0,
                "attempted_page_count": len(crawl_result.pages),
                "page_status_counts": crawl_result.to_dict().get("page_status_counts"),
                "recovery_attempted": bool(render_config),
                "note": (
                    "The audit stopped before clause processing because no public HTML page "
                    "evidence was acquired. This prevents a misleading compliance score from "
                    "being produced without website evidence."
                ),
            }
            json_report = build_json_report(result)
            result["reports"] = {
                "json": json_report,
                "html": build_html_report(json_report),
            }
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "acquisition_failed",
                    "Audit stopped before processing because no HTML page evidence was acquired.",
                    result["acquisition_failure"],
                )
                store.finish_run(
                    audit_id,
                    status="failed",
                    final_url=result.get("url"),
                    error=result["error"],
                    score=result.get("score"),
                    crawl=result.get("crawl"),
                    json_report=result["reports"]["json"],
                    html_report=result["reports"]["html"],
                )
            return result
        if page_data.get("site_signals"):
            result["site_signals"] = page_data["site_signals"]
        if page_data.get("url_policy"):
            result["url_policy"] = page_data["url_policy"]
        preliminary_multilingual_manifest = build_multilingual_pair_manifest(result.get("crawl"))
        language_targets = sorted(
            {
                str(pair.get("target_url"))
                for pair in preliminary_multilingual_manifest.get("pairs") or []
                if pair.get("status") == "target_not_acquired" and pair.get("target_url")
            }
        )
        if language_targets and not audit_cancelled:
            language_target_limit = min(
                len(language_targets),
                max(1, min(effective_crawl_config.max_pages, 100)),
            )
            selected_language_targets = language_targets[:language_target_limit]
            language_crawl_config = replace(
                effective_crawl_config,
                max_pages=language_target_limit,
                max_depth=0,
                max_crawl_seconds=min(effective_crawl_config.max_crawl_seconds, 180.0),
                include_sitemap=False,
                max_sitemap_urls=0,
                max_discovered_urls=language_target_limit,
            )
            acquired_primary_urls = {
                str(page.get("final_url") or page.get("requested_url"))
                for page in (result.get("crawl") or {}).get("pages") or []
                if isinstance(page, dict) and (page.get("final_url") or page.get("requested_url"))
            }
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "language_target_crawl_started",
                    "Bounded crawl of explicit unresolved language targets started.",
                    {
                        "target_count": len(language_targets),
                        "selected_target_count": len(selected_language_targets),
                        "max_pages": language_target_limit,
                    },
                )
            language_target_crawl_result = crawl_site(
                url,
                config=language_crawl_config,
                should_cancel=should_cancel,
                supplemental_urls=selected_language_targets,
                supplemental_source="language_link",
                crawl_seed=False,
                excluded_urls=acquired_primary_urls,
            )
            if artifact_manifest and artifacts and audit_id:
                artifact_manifest.text_snapshots.extend(
                    artifacts.write_crawl_text_snapshots(audit_id, language_target_crawl_result)
                )
                artifact_manifest.html_snapshots.extend(
                    artifacts.write_crawl_html_snapshots(audit_id, language_target_crawl_result)
                )
            language_target_crawl = language_target_crawl_result.to_dict()
            result["language_target_crawl"] = language_target_crawl
            supplemental_crawl_results.append(language_target_crawl_result)
            result["multilingual_pair_manifest"] = build_multilingual_pair_manifest(
                result.get("crawl"),
                language_target_crawl,
            )
            final_language_page_data = build_audit_page_from_crawls(
                crawl_result,
                language_target_crawl_result,
            )
            final_language_static_result = run_full_audit(final_language_page_data)
            result["findings"] = final_language_static_result.get("findings", result.get("findings", []))
            result["score"] = final_language_static_result.get("score", result.get("score", {}))
            result["site_signals"] = final_language_page_data.get("site_signals", result.get("site_signals"))
            result["security_evidence"]["headers"] = collect_security_header_evidence(
                {
                    "pages": [
                        *((result.get("crawl") or {}).get("pages") or []),
                        *(language_target_crawl.get("pages") or []),
                    ]
                }
            )
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "language_target_crawl_finished",
                    "Bounded crawl of explicit unresolved language targets finished.",
                    {
                        "status": language_target_crawl.get("status"),
                        "attempted_page_count": len(language_target_crawl.get("pages") or []),
                        "remaining_unselected_target_count": max(
                            len(language_targets) - len(selected_language_targets),
                            0,
                        ),
                    },
                )
            refresh_cancellation_state()
        else:
            result["multilingual_pair_manifest"] = preliminary_multilingual_manifest
        if not audit_cancelled:
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "link_check_started",
                    "Passive link status evidence collection started.",
                )
            link_check_scope = dict(result.get("crawl") or {})
            if result.get("language_target_crawl"):
                link_check_scope["pages"] = [
                    *((link_check_scope.get("pages") or [])),
                    *((result.get("language_target_crawl") or {}).get("pages") or []),
                ]
            link_check = check_links(
                link_check_scope,
                LinkCheckConfig(
                    audit_mode=audit_mode,
                    max_links=int((audit_profile or {}).get("link_check_max_links", 500)),
                    timeout_seconds=float((audit_profile or {}).get("link_check_timeout_seconds", 10.0)),
                    max_total_seconds=float((audit_profile or {}).get("link_check_max_total_seconds", 120.0)),
                ),
                should_cancel=should_cancel,
            )
            result["link_check"] = link_check
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "link_check_finished",
                    "Passive link status evidence collection finished.",
                    link_check.get("summary"),
                )
            if link_check.get("status") == "cancelled":
                mark_audit_cancelled()
            else:
                refresh_cancellation_state()
        if security_config and result.get("url") and not audit_cancelled:
            if store and audit_id:
                store.record_event(audit_id, "security_probe_started", "Passive security/TLS evidence collection started.")
            tls_metadata = collect_tls_metadata(result["url"], security_config).to_dict()
            result["security_evidence"]["tls"] = tls_metadata
            result["security_evidence"]["summary"] = {
                "tls_status": tls_metadata.get("status"),
                "tls_version": tls_metadata.get("tls_version"),
                "certificate_sha256": (tls_metadata.get("certificate") or {}).get("sha256"),
                "security_headers_status": result["security_evidence"]["headers"].get("status"),
                "security_note": (
                    "Passive TLS and HTTP header evidence is collected without invasive scanning. "
                    "It supports cybersecurity checks but does not replace a full security audit."
                ),
            }
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "security_probe_finished",
                    "Passive security/TLS evidence collection finished.",
                    result["security_evidence"]["summary"],
                )
            refresh_cancellation_state()
        if render_config and result.get("url") and not audit_cancelled:
            effective_render_config = render_config
            if artifact_manifest and artifacts and audit_id and render_config.screenshot_dir is None:
                effective_render_config = replace(
                    render_config,
                    screenshot_dir=artifacts.screenshot_dir(audit_id),
                    capture_screenshot=True,
                )
            render_browser_engines = tuple(
                (audit_profile or {}).get("render_browser_engines")
                or (effective_render_config.browser_engine,)
            )
            cross_browser_pages = _non_negative_profile_int(
                audit_profile,
                "render_cross_browser_pages",
                effective_render_config.max_pages,
            )
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "render_started",
                    "Rendered-page evidence capture started.",
                    {
                        "max_pages": effective_render_config.max_pages,
                        "browser_engines": list(render_browser_engines),
                        "cross_browser_pages": cross_browser_pages,
                        "max_total_seconds": float((audit_profile or {}).get("render_max_total_seconds", 180.0)),
                    },
                )
            render_scope_crawl = dict(result.get("crawl") or {})
            if result.get("language_target_crawl"):
                render_scope_crawl["pages"] = [
                    *((render_scope_crawl.get("pages") or [])),
                    *((result.get("language_target_crawl") or {}).get("pages") or []),
                ]
            render_target_manifest = build_render_target_manifest(
                render_scope_crawl,
                effective_render_config.max_pages,
            )
            render_targets = render_target_manifest.pop("_selected_pages", [])
            result["render_target_manifest"] = render_target_manifest
            if not render_targets:
                render_targets = [{"final_url": result["url"], "source": "primary_result", "depth": 0}]
            render_attempt_plan = _build_render_attempt_plan(
                render_targets,
                render_browser_engines,
                cross_browser_pages,
            )
            rendered_pages = []
            accessibility_analyses = []
            external_accessibility_analyses = []
            render_environment_blocked = False
            render_time_budget_exceeded = False
            render_started_at = monotonic()
            render_max_total_seconds = float((audit_profile or {}).get("render_max_total_seconds", 180.0))
            primary_render_attempt_count = sum(
                1 for _target, browser_engine in render_attempt_plan if browser_engine == render_browser_engines[0]
            )
            primary_render_finished_recorded = False
            for attempt_index, (target, browser_engine) in enumerate(render_attempt_plan, start=1):
                if refresh_cancellation_state():
                    break
                elapsed_render_seconds = monotonic() - render_started_at
                remaining_render_seconds = render_max_total_seconds - elapsed_render_seconds
                if remaining_render_seconds <= 0:
                    render_time_budget_exceeded = True
                    if store and audit_id:
                        store.record_event(
                            audit_id,
                            "render_time_budget_exceeded",
                            "Remaining rendered captures were skipped because the render time budget was reached.",
                            {
                                "completed_attempts": len(rendered_pages),
                                "planned_render_attempt_count": len(render_attempt_plan),
                                "remaining_attempt_count": max(len(render_attempt_plan) - attempt_index + 1, 0),
                                "max_total_seconds": render_max_total_seconds,
                            },
                    )
                    break
                target_url = target.get("final_url") or target.get("requested_url") or result["url"]
                attempt_timeout_ms = max(
                    1_000,
                    min(effective_render_config.timeout_ms, int(remaining_render_seconds * 1000)),
                )
                engine_render_config = replace(
                    effective_render_config,
                    browser_engine=str(browser_engine),
                    timeout_ms=attempt_timeout_ms,
                )
                if store and audit_id:
                    store.record_event(
                        audit_id,
                        "render_attempt_started",
                        f"Rendered capture attempt {attempt_index}/{len(render_attempt_plan)} started.",
                        {
                            "attempt_index": attempt_index,
                            "completed_attempts": len(rendered_pages),
                            "planned_render_attempt_count": len(render_attempt_plan),
                            "target_url": str(target_url),
                            "browser_engine": str(browser_engine),
                            "timeout_ms": attempt_timeout_ms,
                            "remaining_render_seconds": round(remaining_render_seconds, 3),
                        },
                    )
                rendered_evidence = capture_rendered_page(str(target_url), engine_render_config).to_dict()
                rendered_evidence["crawl_page"] = {
                    "requested_url": target.get("requested_url"),
                    "final_url": target.get("final_url"),
                    "depth": target.get("depth"),
                    "source": target.get("source"),
                    "page_classification": (target.get("signals") or {}).get("page_classification"),
                    "cross_browser_sample": browser_engine != render_browser_engines[0],
                }
                rendered_pages.append(rendered_evidence)
                accessibility_analyses.append(analyze_rendered_accessibility(rendered_evidence))
                if rendered_evidence.get("external_accessibility_analysis"):
                    external_accessibility_analyses.append(rendered_evidence["external_accessibility_analysis"])
                if store and audit_id:
                    store.record_event(
                        audit_id,
                        "render_attempt_finished",
                        f"Rendered capture attempt {attempt_index}/{len(render_attempt_plan)} finished with status '{rendered_evidence.get('status')}'.",
                        {
                            "attempt_index": attempt_index,
                            "completed_attempts": len(rendered_pages),
                            "planned_render_attempt_count": len(render_attempt_plan),
                            "target_url": str(target_url),
                            "browser_engine": str(browser_engine),
                            "status": rendered_evidence.get("status"),
                            "error": rendered_evidence.get("error"),
                        },
                    )
                if (
                    store
                    and audit_id
                    and not primary_render_finished_recorded
                    and attempt_index >= primary_render_attempt_count
                ):
                    primary_render_finished_recorded = True
                    store.record_event(
                        audit_id,
                        "primary_render_targets_finished",
                        "Primary-browser rendered target captures finished; bounded cross-browser sampling may continue.",
                        {
                            "completed_attempts": len(rendered_pages),
                            "primary_render_attempt_count": primary_render_attempt_count,
                            "planned_render_attempt_count": len(render_attempt_plan),
                            "remaining_attempt_count": max(len(render_attempt_plan) - attempt_index, 0),
                        },
                    )
                if attempt_index == 1 and _is_render_environment_blocked(rendered_evidence):
                    render_environment_blocked = True
                    if store and audit_id:
                        store.record_event(
                            audit_id,
                            "render_skipped_after_environment_block",
                            "Remaining rendered captures were skipped because the local browser runtime is blocked.",
                            {
                                "completed_attempts": len(rendered_pages),
                                "planned_render_attempt_count": len(render_attempt_plan),
                                "remaining_attempt_count": max(len(render_attempt_plan) - attempt_index, 0),
                                "first_error": rendered_evidence.get("error"),
                            },
                        )
                    break
            result["rendered_pages"] = rendered_pages
            result["accessibility_analyses"] = accessibility_analyses
            result["external_accessibility_analyses"] = external_accessibility_analyses
            result["render_runtime_status"] = {
                "environment_blocked": render_environment_blocked,
                "time_budget_exceeded": render_time_budget_exceeded,
                "attempted_render_count": len(rendered_pages),
                "planned_render_attempt_count": len(render_attempt_plan),
                "max_total_seconds": render_max_total_seconds,
                "note": (
                    "Rendered browser capture was skipped after the first local-runtime block; "
                    "the audit continues with HTTP crawl/static evidence."
                    if render_environment_blocked
                    else "Rendered browser capture stopped at the configured time budget; "
                    "the audit continues with completed render evidence."
                    if render_time_budget_exceeded
                    else "Rendered browser capture completed or ended through normal cancellation."
                ),
            }
            result["rendered_link_discovery"] = build_rendered_link_discovery_manifest(
                rendered_pages,
                render_scope_crawl,
            )
            rendered_route_targets = [
                str(link.get("url"))
                for link in (result["rendered_link_discovery"].get("internal_rendered_only_links") or [])
                if link.get("url")
            ]
            if rendered_route_targets and not refresh_cancellation_state():
                rendered_route_page_limit = min(len(rendered_route_targets), 25)
                rendered_route_config = replace(
                    effective_crawl_config,
                    max_pages=rendered_route_page_limit,
                    max_depth=0,
                    max_crawl_seconds=min(effective_crawl_config.max_crawl_seconds, 120.0),
                    include_sitemap=False,
                    max_sitemap_urls=0,
                    max_discovered_urls=max(rendered_route_page_limit, min(len(rendered_route_targets), 250)),
                )
                if store and audit_id:
                    store.record_event(
                        audit_id,
                        "rendered_route_crawl_started",
                        "Bounded crawl of rendered-only internal routes started.",
                        {
                            "target_count": len(rendered_route_targets),
                            "max_pages": rendered_route_page_limit,
                        },
                    )
                rendered_route_crawl_result = crawl_site(
                    url,
                    config=rendered_route_config,
                    should_cancel=should_cancel,
                    progress_callback=record_rendered_route_crawl_progress if store and audit_id else None,
                    supplemental_urls=rendered_route_targets,
                    crawl_seed=False,
                )
                if artifact_manifest and artifacts and audit_id:
                    artifact_manifest.text_snapshots.extend(
                        artifacts.write_crawl_text_snapshots(audit_id, rendered_route_crawl_result)
                    )
                    artifact_manifest.html_snapshots.extend(
                        artifacts.write_crawl_html_snapshots(audit_id, rendered_route_crawl_result)
                    )
                rendered_route_crawl = rendered_route_crawl_result.to_dict()
                if hasattr(rendered_route_crawl_result, "pages"):
                    supplemental_crawl_results.append(rendered_route_crawl_result)
                rendered_route_pages = rendered_route_crawl.get("pages") or []
                completed_rendered_route_pages = [
                    page
                    for page in rendered_route_pages
                    if isinstance(page, dict) and page.get("status") == "completed"
                ]
                result["rendered_route_crawl"] = rendered_route_crawl
                if hasattr(crawl_result, "pages") and hasattr(rendered_route_crawl_result, "pages"):
                    result["site_signals"] = aggregate_site_signals(crawl_result, rendered_route_crawl_result)
                route_link_check = check_links(
                    rendered_route_crawl,
                    LinkCheckConfig(
                        audit_mode=audit_mode,
                        max_links=min(int((audit_profile or {}).get("link_check_max_links", 500)), 250),
                        timeout_seconds=float((audit_profile or {}).get("link_check_timeout_seconds", 10.0)),
                        max_total_seconds=min(
                            float((audit_profile or {}).get("link_check_max_total_seconds", 120.0)),
                            60.0,
                        ),
                    ),
                    should_cancel=should_cancel,
                )
                result["link_check"] = merge_link_checks(result.get("link_check"), route_link_check)
                combined_security_crawl = {
                    "pages": [
                        *((result.get("crawl") or {}).get("pages") or []),
                        *((result.get("language_target_crawl") or {}).get("pages") or []),
                        *(rendered_route_crawl.get("pages") or []),
                    ]
                }
                result["security_evidence"]["headers"] = collect_security_header_evidence(combined_security_crawl)
                result["rendered_link_discovery"]["second_pass"] = {
                    "status": rendered_route_crawl_result.status,
                    "target_count": len(rendered_route_targets),
                    "attempted_page_count": len(rendered_route_pages),
                    "completed_page_count": len(completed_rendered_route_pages),
                    "max_pages": rendered_route_page_limit,
                    "remaining_target_count": max(
                        len(rendered_route_targets) - len(rendered_route_pages),
                        0,
                    ),
                    "note": (
                        "Rendered-only internal routes were fetched in a bounded, robots-aware second pass. "
                        "This evidence remains separately identified from the primary crawl."
                    ),
                }
                if store and audit_id:
                    store.record_event(
                        audit_id,
                        "rendered_route_crawl_finished",
                        "Bounded crawl of rendered-only internal routes finished.",
                        result["rendered_link_discovery"]["second_pass"],
                    )
                    store.save_checkpoint(
                        audit_id,
                        crawl=result["crawl"],
                        final_url=result.get("url"),
                        status="running",
                        stage="rendered_route_crawl",
                    )
            result["rendered_evidence"] = rendered_pages[0] if rendered_pages else None
            result["accessibility_analysis"] = accessibility_analyses[0] if accessibility_analyses else None
            result["vlm_screenshot_manifest"] = build_vlm_screenshot_manifest(
                rendered_pages,
                result.get("render_target_manifest"),
            )
            result["browser_evidence"] = build_clause_targeted_browser_evidence(rendered_pages)
            if artifact_manifest and artifacts:
                artifact_manifest.screenshots.extend(artifacts.collect_screenshots(rendered_pages))
            if store and audit_id:
                status_counts: dict[str, int] = {}
                for page in rendered_pages:
                    status = str(page.get("status", "unknown"))
                    status_counts[status] = status_counts.get(status, 0) + 1
                store.record_event(
                    audit_id,
                    "render_finished",
                    f"Rendered-page evidence capture finished for {len(rendered_pages)} page(s).",
                    {
                        "status_counts": status_counts,
                        "cancelled": audit_cancelled,
                        "captured_page_count": len(rendered_pages),
                        "planned_page_count": len(render_targets),
                        "planned_render_attempt_count": len(render_attempt_plan),
                        "cross_browser_pages": min(cross_browser_pages, len(render_targets)),
                    },
                )
        if supplemental_crawl_results and hasattr(crawl_result, "pages"):
            final_page_data = build_audit_page_from_crawls(crawl_result, *supplemental_crawl_results)
            final_static_result = run_full_audit(final_page_data)
            final_site_crawl = final_page_data.get("site_crawl")
            if isinstance(final_site_crawl, dict):
                result["crawl"] = final_site_crawl
            result["findings"] = final_static_result.get("findings", result.get("findings", []))
            result["score"] = final_static_result.get("score", result.get("score", {}))
            result["site_signals"] = final_page_data.get("site_signals", result.get("site_signals"))
            result["security_evidence"]["headers"] = collect_security_header_evidence(result.get("crawl"))
            result["scanner_input_scope"] = {
                "acquisition_pass_count": len(supplemental_crawl_results) + 1,
                "completed_page_count": len(
                    [
                        page
                        for page in (final_page_data.get("site_crawl") or {}).get("pages") or []
                        if isinstance(page, dict) and page.get("status") == "completed"
                    ]
                ),
                "includes_supplemental_rendered_routes": bool(result.get("rendered_route_crawl")),
                "includes_supplemental_language_targets": bool(result.get("language_target_crawl")),
                "note": (
                    "Static deterministic scanners were rerun after supplemental acquisition "
                    "so findings and evidence locations consume the final merged public-site scope."
                ),
            }
        if soft_404_config and not audit_cancelled:
            soft_404_crawl = dict(result["crawl"])
            if result.get("rendered_route_crawl"):
                soft_404_crawl["pages"] = [
                    *(soft_404_crawl.get("pages") or []),
                    *((result["rendered_route_crawl"] or {}).get("pages") or []),
                ]
            if store and audit_id:
                store.record_event(audit_id, "soft_404_probe_started", "Controlled soft-404 evidence probe started.")
            result["soft_404_evidence"] = probe_soft_404s(soft_404_crawl, soft_404_config)
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "soft_404_probe_finished",
                    "Controlled soft-404 evidence probe finished.",
                    result["soft_404_evidence"].get("summary"),
                )
            refresh_cancellation_state()
        if result.get("site_signals") is not None:
            static_documents = list((result.get("site_signals") or {}).get("document_inventory") or [])
            rendered_documents = build_rendered_document_inventory(result.get("rendered_pages"))
            merged_documents = merge_document_inventories(static_documents, rendered_documents)
            result["site_signals"]["document_inventory"] = merged_documents
            result["site_signals"]["duplicate_document_groups"] = group_duplicate_documents(merged_documents)
            result["site_signals"]["site_total_document_links"] = len(merged_documents)
            result["document_link_count"] = len(merged_documents)
            result["rendered_document_inventory"] = {
                "schema_version": "1.0",
                "document_count": len(rendered_documents),
                "documents": rendered_documents,
                "note": "Documents discovered from rendered DOM links are merged with static crawl document inventory.",
            }
        result["multilingual_pair_manifest"] = build_multilingual_pair_manifest(
            result.get("crawl"),
            result.get("language_target_crawl"),
            result.get("rendered_route_crawl"),
        )
        result["document_evidence_plan"] = build_document_evidence_plan(result.get("site_signals"))
        refresh_cancellation_state()
        if document_fetch_config and artifacts and audit_id and not audit_cancelled:
            if store:
                store.record_event(
                    audit_id,
                    "document_fetch_started",
                    "Document evidence fetch started.",
                    {"max_documents": document_fetch_config.max_documents},
                )
            document_fetch = fetch_document_evidence(
                result["document_evidence_plan"],
                artifacts.documents_dir(audit_id),
                document_fetch_config,
                should_cancel=should_cancel,
            )
            result["document_fetch"] = document_fetch
            if artifact_manifest:
                artifact_manifest.documents.extend(document_fetch.get("documents") or [])
            if store:
                store.record_event(
                    audit_id,
                    "document_fetch_finished",
                    "Document evidence fetch finished.",
                    document_fetch.get("summary"),
                )
            if document_fetch.get("status") == "cancelled":
                mark_audit_cancelled()
            else:
                refresh_cancellation_state()
        if document_fetch_config and not audit_cancelled:
            ocr_readiness = check_ocr_readiness().to_dict()
            result["ocr_readiness"] = ocr_readiness
            if store and audit_id:
                store.record_event(
                    audit_id,
                    "ocr_readiness_checked",
                    "OCR runtime readiness checked.",
                    {
                        "ready_for_ocr": ocr_readiness.get("ready_for_ocr"),
                        "python_adapter_available": ocr_readiness.get("python_adapter_available"),
                        "native_runtime_available": ocr_readiness.get("native_runtime_available"),
                    },
                )
        if artifact_manifest:
            result["artifact_manifest"] = artifact_manifest.to_dict()
        processing_started_at = record_stage_started(
            "processing_engine",
            "Audit processing engine started.",
            {
                "seed_finding_count": len(result.get("findings") or []),
                "completed_page_count": len(
                    [
                        page
                        for page in (result.get("crawl") or {}).get("pages") or []
                        if isinstance(page, dict) and page.get("status") == "completed"
                    ]
                ),
                "rendered_page_count": len(result.get("rendered_pages") or []),
                "document_fetch_status": (result.get("document_fetch") or {}).get("status"),
            },
        )
        result.update(
            run_processing_engine(
                result,
                seed_findings=result.get("findings", []),
                audit_mode=audit_mode.value,
                ai_adapter=ai_adapter,
                benchmark_readiness=load_configured_ai_layer_readiness(),
                should_cancel=should_cancel,
            )
        )
        record_stage_finished(
            "processing_engine",
            processing_started_at,
            "Audit processing engine finished.",
            {
                "accepted_finding_count": (result.get("engine_assessment") or {}).get(
                    "accepted_finding_count"
                ),
                "scored_checks": (result.get("score") or {}).get("scored_checks"),
                "ai_stopped_reason": (result.get("ai_execution") or {}).get("stopped_reason"),
                "ai_attempted_task_count": (result.get("ai_execution") or {}).get(
                    "attempted_task_count"
                ),
                "ai_remaining_task_count": (result.get("ai_execution") or {}).get(
                    "remaining_task_count"
                ),
            },
        )
        refresh_cancellation_state()
        report_started_at = record_stage_started(
            "report_build",
            "Audit report build started.",
            {
                "score_available": bool(result.get("score")),
                "evidence_item_count": len((result.get("evidence_graph") or {}).get("evidence_items") or []),
                "artifact_manifest_available": bool(result.get("artifact_manifest")),
            },
        )
        json_report = build_json_report(result)
        result["reports"] = {
            "json": json_report,
            "html": build_html_report(json_report),
        }
        record_stage_finished(
            "report_build",
            report_started_at,
            "Audit report build finished.",
            {
                "finding_count": len((json_report or {}).get("findings") or []),
                "html_report_chars": len(result["reports"]["html"]),
            },
        )
        if artifact_manifest and artifacts and audit_id:
            artifact_started_at = record_stage_started(
                "artifact_write",
                "Audit artifact write started.",
                {
                    "html_snapshot_count": len(artifact_manifest.html_snapshots),
                    "text_snapshot_count": len(artifact_manifest.text_snapshots),
                    "screenshot_count": len(artifact_manifest.screenshots),
                    "document_count": len(artifact_manifest.documents),
                },
            )
            artifact_manifest.add_file(
                "evidence_graph",
                artifacts.write_json(audit_id, "evidence_graph.json", result["evidence_graph"])
            )
            if result.get("render_target_manifest"):
                artifact_manifest.add_file(
                    "render_target_manifest",
                    artifacts.write_json(
                        audit_id,
                        "render_target_manifest.json",
                        result["render_target_manifest"],
                    ),
                )
            if result.get("vlm_screenshot_manifest"):
                artifact_manifest.add_file(
                    "vlm_screenshot_manifest",
                    artifacts.write_json(
                        audit_id,
                        "vlm_screenshot_manifest.json",
                        result["vlm_screenshot_manifest"],
                    ),
                )
            if result.get("browser_evidence"):
                artifact_manifest.add_file(
                    "browser_evidence",
                    artifacts.write_json(
                        audit_id,
                        "browser_evidence.json",
                        result["browser_evidence"],
                    ),
                )
            if result.get("multilingual_pair_manifest"):
                artifact_manifest.add_file(
                    "multilingual_pair_manifest",
                    artifacts.write_json(
                        audit_id,
                        "multilingual_pair_manifest.json",
                        result["multilingual_pair_manifest"],
                    ),
                )
            if result.get("execution_plan"):
                artifact_manifest.add_file(
                    "execution_plan",
                    artifacts.write_json(
                        audit_id,
                        "execution_plan.json",
                        result["execution_plan"],
                    ),
                )
            if result.get("ai_task_plan"):
                artifact_manifest.add_file(
                    "ai_task_plan",
                    artifacts.write_json(
                        audit_id,
                        "ai_task_plan.json",
                        result["ai_task_plan"],
                    ),
                )
            if result.get("ai_task_readiness"):
                artifact_manifest.add_file(
                    "ai_task_readiness",
                    artifacts.write_json(
                        audit_id,
                        "ai_task_readiness.json",
                        result["ai_task_readiness"],
                    ),
                )
            if result.get("ai_execution"):
                artifact_manifest.add_file(
                    "ai_execution",
                    artifacts.write_json(
                        audit_id,
                        "ai_execution.json",
                        result["ai_execution"],
                    ),
                )
            if result.get("ai_layer_readiness"):
                artifact_manifest.add_file(
                    "ai_layer_readiness",
                    artifacts.write_json(
                        audit_id,
                        "ai_layer_readiness.json",
                        result["ai_layer_readiness"],
                    ),
                )
            if result.get("ai_scoring_gate"):
                artifact_manifest.add_file(
                    "ai_scoring_gate",
                    artifacts.write_json(
                        audit_id,
                        "ai_scoring_gate.json",
                        result["ai_scoring_gate"],
                    ),
                )
            if result.get("ai_scoring_gate_validation"):
                artifact_manifest.add_file(
                    "ai_scoring_gate_validation",
                    artifacts.write_json(
                        audit_id,
                        "ai_scoring_gate_validation.json",
                        result["ai_scoring_gate_validation"],
                    ),
                )
            if result.get("ai_review_observations"):
                artifact_manifest.add_file(
                    "ai_review_observations",
                    artifacts.write_json(
                        audit_id,
                        "ai_review_observations.json",
                        result["ai_review_observations"],
                    ),
                )
            if result.get("ai_finding_merge"):
                artifact_manifest.add_file(
                    "ai_finding_merge",
                    artifacts.write_json(
                        audit_id,
                        "ai_finding_merge.json",
                        result["ai_finding_merge"],
                    ),
                )
            if result.get("engine_decision_validation"):
                artifact_manifest.add_file(
                    "engine_decision_validation",
                    artifacts.write_json(
                        audit_id,
                        "engine_decision_validation.json",
                        result["engine_decision_validation"],
                    ),
                )
            if result.get("engine_assessment"):
                artifact_manifest.add_file(
                    "engine_assessment",
                    artifacts.write_json(
                        audit_id,
                        "engine_assessment.json",
                        result["engine_assessment"],
                    ),
                )
            if result.get("audit_engine_ledger"):
                artifact_manifest.add_file(
                    "audit_engine_ledger",
                    artifacts.write_json(
                        audit_id,
                        "audit_engine_ledger.json",
                        result["audit_engine_ledger"],
                    ),
                )
            if result.get("engine_coverage_matrix"):
                artifact_manifest.add_file(
                    "engine_coverage_matrix",
                    artifacts.write_json(
                        audit_id,
                        "engine_coverage_matrix.json",
                        result["engine_coverage_matrix"],
                    ),
                )
            if result.get("clause_execution"):
                artifact_manifest.add_file(
                    "clause_execution",
                    artifacts.write_json(
                        audit_id,
                        "clause_execution.json",
                        result["clause_execution"],
                    ),
                )
            if result.get("external_accessibility_analyses"):
                artifact_manifest.add_file(
                    "external_accessibility",
                    artifacts.write_json(
                        audit_id,
                        "external_accessibility.json",
                        result["external_accessibility_analyses"],
                    ),
                )
            if result.get("rendered_link_discovery"):
                artifact_manifest.add_file(
                    "rendered_link_discovery",
                    artifacts.write_json(
                        audit_id,
                        "rendered_link_discovery.json",
                        result["rendered_link_discovery"],
                    ),
                )
            if result.get("rendered_route_crawl"):
                artifact_manifest.add_file(
                    "rendered_route_crawl",
                    artifacts.write_json(
                        audit_id,
                        "rendered_route_crawl.json",
                        result["rendered_route_crawl"],
                    ),
                )
            if result.get("language_target_crawl"):
                artifact_manifest.add_file(
                    "language_target_crawl",
                    artifacts.write_json(
                        audit_id,
                        "language_target_crawl.json",
                        result["language_target_crawl"],
                    ),
                )
            if result.get("link_check"):
                artifact_manifest.add_file(
                    "link_check",
                    artifacts.write_json(audit_id, "link_check.json", result["link_check"])
                )
            if result.get("soft_404_evidence"):
                artifact_manifest.add_file(
                    "soft_404_evidence",
                    artifacts.write_json(audit_id, "soft_404_evidence.json", result["soft_404_evidence"])
                )
            artifact_manifest.add_file(
                "json_report",
                artifacts.write_json(
                    audit_id,
                    "reports/gigw-audit-report.json",
                    build_compact_json_report(result["reports"]["json"]),
                ),
                record_hash=False,
            )
            artifact_manifest.add_file(
                "html_report",
                artifacts.write_text(audit_id, "reports/gigw-audit-report.html", result["reports"]["html"]),
                record_hash=False,
            )
            result["artifact_manifest"] = artifact_manifest.to_dict()
            result["reports"]["json"]["artifacts"] = result["artifact_manifest"]
            result["reports"]["json"]["summary"]["artifacts"] = {
                "artifact_root": result["artifact_manifest"]["artifact_root"],
                "html_snapshot_count": len(result["artifact_manifest"]["html_snapshots"]),
                "text_snapshot_count": len(result["artifact_manifest"].get("text_snapshots") or []),
                "screenshot_count": len(result["artifact_manifest"]["screenshots"]),
                "document_artifact_count": len(result["artifact_manifest"].get("documents") or []),
                "file_count": len(result["artifact_manifest"]["files"]),
                "artifact_note": result["artifact_manifest"]["artifact_note"],
            }
            result["reports"]["html"] = build_html_report(result["reports"]["json"])
            artifacts.write_json(
                audit_id,
                "reports/gigw-audit-report.json",
                build_compact_json_report(result["reports"]["json"]),
            )
            artifacts.write_text(audit_id, "reports/gigw-audit-report.html", result["reports"]["html"])
            artifact_manifest.add_file(
                "artifact_integrity",
                artifacts.write_json(
                    audit_id,
                    "artifact_integrity.json",
                    validate_artifact_manifest(artifact_manifest.to_dict()),
                ),
                record_hash=False,
            )
            result["artifact_manifest"] = artifact_manifest.to_dict()
            result["artifact_integrity"] = validate_artifact_manifest(result["artifact_manifest"])
            artifacts.write_json(audit_id, "artifact_integrity.json", result["artifact_integrity"])
            result["reports"]["json"]["artifacts"] = result["artifact_manifest"]
            result["reports"]["json"]["artifact_integrity"] = result["artifact_integrity"]
            result["reports"]["json"]["summary"]["artifacts"].update(
                {
                    "file_count": len(result["artifact_manifest"]["files"]),
                    "integrity_valid": result["artifact_integrity"]["valid"],
                    "missing_artifact_count": result["artifact_integrity"]["missing_count"],
                    "hash_mismatch_count": result["artifact_integrity"]["hash_mismatch_count"],
                }
            )
            result["reports"]["html"] = build_html_report(result["reports"]["json"])
            artifacts.write_json(
                audit_id,
                "reports/gigw-audit-report.json",
                build_compact_json_report(result["reports"]["json"]),
            )
            artifacts.write_text(audit_id, "reports/gigw-audit-report.html", result["reports"]["html"])
            record_stage_finished(
                "artifact_write",
                artifact_started_at,
                "Audit artifact write finished.",
                {
                    "file_count": len(artifact_manifest.files),
                    "integrity_valid": result["artifact_integrity"]["valid"],
                    "missing_artifact_count": result["artifact_integrity"]["missing_count"],
                    "hash_mismatch_count": result["artifact_integrity"]["hash_mismatch_count"],
                },
            )
        if output_dir:
            written_reports = write_reports(
                result["reports"],
                output_dir,
                report_stem=safe_report_stem(result.get("url") or url),
            )
            result["report_files"] = written_reports.to_dict()
        if store and audit_id:
            stored_report_files = dict(result.get("report_files") or {})
            if artifact_manifest:
                for report_name in ("json_report", "html_report"):
                    report_path = artifact_manifest.files.get(report_name)
                    if report_path:
                        stored_report_files[report_name] = report_path
            store.finish_run(
                audit_id,
                status=result.get("status", "failed"),
                final_url=result.get("url"),
                error=result.get("error"),
                score=result.get("score"),
                crawl=result.get("crawl"),
                json_report=result.get("reports", {}).get("json"),
                html_report=result.get("reports", {}).get("html"),
                report_files=stored_report_files or None,
                store_reports_inline=not bool(
                    stored_report_files.get("json_report")
                    and stored_report_files.get("html_report")
                ),
            )
        return result
    except Exception as error:
        if store and audit_id:
            store.finish_run(
                audit_id,
                status="error",
                final_url=result.get("url"),
                error=str(error),
                score=result.get("score"),
                crawl=result.get("crawl"),
                json_report=(result.get("reports") or {}).get("json"),
                html_report=(result.get("reports") or {}).get("html"),
                report_files=result.get("report_files"),
                store_reports_inline=not bool(result.get("report_files")),
            )
        raise
