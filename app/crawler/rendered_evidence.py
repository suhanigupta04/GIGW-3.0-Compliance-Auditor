from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit

from app.accessibility.external_engine import AxeEngineConfig, run_axe_on_page
from app.core.enums import AuditMode
from app.crawler.evidence_extractor import extract_html_signals
from app.crawler.site_crawler import DEFAULT_USER_AGENT
from app.crawler.url_policy import DnsResolver, evaluate_dns_policy, evaluate_url_policy, resolve_hostname_addresses


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class RenderConfig:
    audit_mode: AuditMode = AuditMode.READINESS
    max_pages: int = 5
    timeout_ms: int = 30_000
    wait_until: str = "domcontentloaded"
    viewport_width: int = 1366
    viewport_height: int = 768
    browser_engine: str = "chromium"
    user_agent: str = DEFAULT_USER_AGENT
    screenshot_dir: Path | None = None
    capture_screenshot: bool = True
    max_text_chars: int = 4000
    max_links: int = 500
    max_images: int = 500
    max_dom_nodes: int = 500
    max_focusable_elements: int = 300
    max_regional_text_samples: int = 100
    max_console_messages: int = 100
    max_network_events: int = 500
    max_tab_steps: int = 30
    max_safe_toggle_actions: int = 20
    capture_browser_scenarios: bool = True
    capture_external_accessibility: bool = True
    axe_source_path: Path | None = None
    capture_accessibility_snapshot: bool = True
    capture_responsive_screenshots: bool = True
    responsive_viewports: tuple[tuple[str, int, int], ...] = (
        ("narrow_320", 320, 640),
        ("mobile", 390, 844),
        ("tablet", 768, 1024),
    )
    validate_public_dns: bool = True
    dns_resolver: DnsResolver = resolve_hostname_addresses

    def __post_init__(self) -> None:
        if self.max_pages < 1:
            raise ValueError("max_pages must be at least 1.")
        if self.timeout_ms <= 0:
            raise ValueError("timeout_ms must be greater than zero.")
        if self.wait_until not in {"commit", "domcontentloaded", "load", "networkidle"}:
            raise ValueError("wait_until must be one of commit, domcontentloaded, load, or networkidle.")
        if self.viewport_width < 320 or self.viewport_height < 240:
            raise ValueError("viewport dimensions are too small for reliable rendered evidence.")
        if self.browser_engine not in {"chromium", "firefox", "webkit"}:
            raise ValueError("browser_engine must be chromium, firefox, or webkit.")
        if self.max_text_chars < 0:
            raise ValueError("max_text_chars must be zero or greater.")
        if self.max_links < 0 or self.max_images < 0:
            raise ValueError("max_links and max_images must be zero or greater.")
        if self.max_dom_nodes < 0:
            raise ValueError("max_dom_nodes must be zero or greater.")
        if self.max_focusable_elements < 0:
            raise ValueError("max_focusable_elements must be zero or greater.")
        if self.max_regional_text_samples < 0:
            raise ValueError("max_regional_text_samples must be zero or greater.")
        if self.max_console_messages < 0:
            raise ValueError("max_console_messages must be zero or greater.")
        if self.max_network_events < 0:
            raise ValueError("max_network_events must be zero or greater.")
        if self.max_tab_steps < 0:
            raise ValueError("max_tab_steps must be zero or greater.")
        if self.max_safe_toggle_actions < 0:
            raise ValueError("max_safe_toggle_actions must be zero or greater.")
        for name, width, height in self.responsive_viewports:
            if not name or width < 320 or height < 240:
                raise ValueError("responsive viewports require a name and reliable dimensions.")


@dataclass
class RenderedPageEvidence:
    requested_url: str
    status: str
    final_url: str | None = None
    captured_at: str = field(default_factory=_now_iso)
    error: str | None = None
    title: str | None = None
    language: str | None = None
    text_sample: str | None = None
    screenshot_path: str | None = None
    viewport: dict[str, int] = field(default_factory=dict)
    links: list[dict[str, Any]] = field(default_factory=list)
    images: list[dict[str, Any]] = field(default_factory=list)
    forms: list[dict[str, Any]] = field(default_factory=list)
    buttons: list[dict[str, Any]] = field(default_factory=list)
    focusable_elements: list[dict[str, Any]] = field(default_factory=list)
    landmarks: list[dict[str, Any]] = field(default_factory=list)
    headings: list[dict[str, Any]] = field(default_factory=list)
    dom_summary: dict[str, Any] = field(default_factory=dict)
    accessibility_snapshot: dict[str, Any] | None = None
    console_messages: list[dict[str, Any]] = field(default_factory=list)
    page_errors: list[str] = field(default_factory=list)
    performance: dict[str, Any] = field(default_factory=dict)
    network_events: list[dict[str, Any]] = field(default_factory=list)
    media_elements: list[dict[str, Any]] = field(default_factory=list)
    live_regions: list[dict[str, Any]] = field(default_factory=list)
    regional_text_evidence: list[dict[str, Any]] = field(default_factory=list)
    interaction_trace: dict[str, Any] = field(default_factory=dict)
    responsive_snapshots: list[dict[str, Any]] = field(default_factory=list)
    browser_scenarios: list[dict[str, Any]] = field(default_factory=list)
    external_accessibility_analysis: dict[str, Any] | None = None
    rendered_signals: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "requested_url": self.requested_url,
            "final_url": self.final_url,
            "status": self.status,
            "captured_at": self.captured_at,
            "error": self.error,
            "title": self.title,
            "language": self.language,
            "text_sample": self.text_sample,
            "screenshot_path": self.screenshot_path,
            "viewport": self.viewport,
            "links": self.links,
            "images": self.images,
            "forms": self.forms,
            "buttons": self.buttons,
            "focusable_elements": self.focusable_elements,
            "landmarks": self.landmarks,
            "headings": self.headings,
            "dom_summary": self.dom_summary,
            "accessibility_snapshot": self.accessibility_snapshot,
            "console_messages": self.console_messages,
            "page_errors": self.page_errors,
            "performance": self.performance,
            "network_events": self.network_events,
            "media_elements": self.media_elements,
            "live_regions": self.live_regions,
            "regional_text_evidence": self.regional_text_evidence,
            "interaction_trace": self.interaction_trace,
            "responsive_snapshots": self.responsive_snapshots,
            "browser_scenarios": self.browser_scenarios,
            "external_accessibility_analysis": self.external_accessibility_analysis,
            "rendered_signals": self.rendered_signals,
            "diagnostics": self.diagnostics,
        }


RenderRunner = Callable[[str, RenderConfig], RenderedPageEvidence]

RENDER_TARGET_PRIORITY = (
    "homepage",
    "accessibility",
    "contact",
    "about",
    "services",
    "documents",
    "privacy",
    "terms",
    "grievance",
    "feedback",
    "help",
    "sitemap",
    "search",
    "hindi",
    "content",
)
FOCUSABLE_SELECTOR = (
    "a[href],button,input:not([type='hidden']),select,textarea,"
    "[tabindex]:not([tabindex='-1']),summary,[role='button'],[role='link'],"
    "iframe,audio[controls],video[controls]"
)
FOCUS_COMPONENT_SELECTOR = (
    "dialog,[role='dialog'],[aria-modal='true'],[role='application'],"
    "[role='grid'],[role='tree'],[role='menu'],[role='tablist']"
)


def _focus_target_key(item: dict[str, Any]) -> tuple[Any, ...]:
    return (item.get("tag"), item.get("id"), item.get("href"), item.get("text"))


def _analyze_focus_component_traversal(tab_sequence: list[dict[str, Any]]) -> dict[str, Any]:
    scoped_steps = [
        item
        for item in tab_sequence
        if isinstance(item, dict) and (item.get("focus_scope") or {}).get("key")
    ]
    scope_keys = sorted(
        {
            str((item.get("focus_scope") or {}).get("key"))
            for item in scoped_steps
        }
    )
    suspected_traps: list[dict[str, Any]] = []
    for scope_key in scope_keys:
        scope_steps = [
            item
            for item in scoped_steps
            if str((item.get("focus_scope") or {}).get("key")) == scope_key
        ]
        first_index = tab_sequence.index(scope_steps[0])
        tail = tab_sequence[first_index:]
        confined_after_entry = bool(tail) and all(
            str((item.get("focus_scope") or {}).get("key")) == scope_key
            for item in tail
        )
        targets = [_focus_target_key(item) for item in scope_steps]
        unique_targets = set(targets)
        repeated_target_count = sum(1 for target in unique_targets if targets.count(target) > 1)
        enough_cycle_evidence = len(scope_steps) >= 4 and len(unique_targets) >= 2 and repeated_target_count >= 2
        if confined_after_entry and enough_cycle_evidence:
            suspected_traps.append(
                {
                    "scope": dict(scope_steps[0].get("focus_scope") or {}),
                    "entry_step": scope_steps[0].get("step"),
                    "last_observed_step": scope_steps[-1].get("step"),
                    "step_count": len(scope_steps),
                    "unique_focus_target_count": len(unique_targets),
                    "repeated_focus_target_count": repeated_target_count,
                    "confined_after_entry": True,
                }
            )
    return {
        "component_scope_count": len(scope_keys),
        "component_scoped_step_count": len(scoped_steps),
        "suspected_focus_trap_count": len(suspected_traps),
        "suspected_focus_traps": suspected_traps,
        "analysis_note": (
            "A suspected trap requires repeated focus cycling across at least two targets while all "
            "remaining bounded Tab steps stay inside the same dialog or custom-widget scope."
        ),
    }


def _render_target_rank(page: dict[str, Any]) -> tuple[int, int, int, str]:
    signals = page.get("signals") or {}
    classification = signals.get("page_classification") or {}
    page_types = classification.get("page_types") or [classification.get("primary_type") or "content"]
    ranks = [
        RENDER_TARGET_PRIORITY.index(page_type)
        for page_type in page_types
        if page_type in RENDER_TARGET_PRIORITY
    ]
    priority = min(ranks) if ranks else RENDER_TARGET_PRIORITY.index("content")
    source_rank = 0 if page.get("source") == "seed" else 1
    depth = int(page.get("depth") or 0)
    return (priority, source_rank, depth, str(page.get("final_url") or page.get("requested_url") or ""))


def _canonical_render_url(url: str | None, base_url: str | None = None) -> str | None:
    if not url:
        return None
    absolute_url, _fragment = urldefrag(urljoin(base_url or "", str(url)))
    parsed = urlsplit(absolute_url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def _page_url(page: dict[str, Any]) -> str | None:
    return _canonical_render_url(page.get("final_url") or page.get("requested_url"))


def _inlink_counts(pages: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for page in pages:
        source_url = _page_url(page)
        for link in (page.get("signals") or {}).get("links") or []:
            target_url = _canonical_render_url(link.get("href"), source_url)
            if not target_url:
                continue
            counts[target_url] = counts.get(target_url, 0) + 1
    return counts


def _render_target_reasons(page: dict[str, Any], inlink_count: int) -> list[str]:
    reasons: list[str] = []
    signals = page.get("signals") or {}
    classification = signals.get("page_classification") or {}
    page_types = classification.get("page_types") or [classification.get("primary_type") or "content"]
    if page.get("source") == "seed":
        reasons.append("seed_url")
    if "homepage" in page_types:
        reasons.append("homepage")
    for page_type in page_types:
        if page_type in RENDER_TARGET_PRIORITY and page_type != "homepage":
            reasons.append(f"gigw_relevant_page_type:{page_type}")
    if page.get("source") == "sitemap":
        reasons.append("sitemap_discovered")
    if int(page.get("depth") or 0) <= 1:
        reasons.append("shallow_navigation_page")
    if inlink_count:
        reasons.append(f"internal_inlinks:{inlink_count}")
    return list(dict.fromkeys(reasons)) or ["crawl_completed_page"]


def build_render_target_manifest(crawl: dict[str, Any] | None, max_pages: int) -> dict[str, Any]:
    """Plan rendered/VLM target pages from public crawl evidence.

    Public analytics are unavailable, so "important" pages are approximated from
    public signals: seed/homepage, GIGW-relevant page type, sitemap discovery,
    shallow navigation depth and internal inlink count.
    """

    if max_pages < 1:
        raise ValueError("max_pages must be at least 1.")
    pages = [
        page
        for page in (crawl or {}).get("pages", []) or []
        if isinstance(page, dict)
        and page.get("status") == "completed"
        and (page.get("final_url") or page.get("requested_url"))
    ]
    inlinks = _inlink_counts(pages)
    candidates: list[dict[str, Any]] = []
    for page in pages:
        page_url = _page_url(page)
        if not page_url:
            continue
        signals = page.get("signals") or {}
        classification = signals.get("page_classification") or {}
        page_types = classification.get("page_types") or [classification.get("primary_type") or "content"]
        rank = _render_target_rank(page)
        inlink_count = inlinks.get(page_url, 0)
        candidates.append(
            {
                "url": page_url,
                "page_title": signals.get("title"),
                "page_types": page_types,
                "primary_type": classification.get("primary_type") or page_types[0],
                "depth": page.get("depth"),
                "source": page.get("source"),
                "inlink_count": inlink_count,
                "target_reasons": _render_target_reasons(page, inlink_count),
                "rank": {
                    "page_type_priority": rank[0],
                    "source_priority": rank[1],
                    "depth": rank[2],
                    "url": rank[3],
                    "inlink_count": inlink_count,
                },
                "crawl_page": page,
            }
        )

    candidates.sort(
        key=lambda candidate: (
            candidate["rank"]["page_type_priority"],
            candidate["rank"]["source_priority"],
            candidate["rank"]["depth"],
            -int(candidate["inlink_count"]),
            candidate["url"],
        )
    )
    selected: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    def select(candidate: dict[str, Any]) -> None:
        if candidate["url"] in seen_urls or len(selected) >= max_pages:
            return
        selected.append(candidate)
        seen_urls.add(candidate["url"])

    # Seed/homepage evidence is mandatory for identity, ownership and visual checks.
    for candidate in candidates:
        if "seed_url" in candidate["target_reasons"] or "homepage" in candidate["target_reasons"]:
            select(candidate)

    # Preserve page-type diversity before spending the remaining budget on popularity proxies.
    for page_type in RENDER_TARGET_PRIORITY:
        for candidate in candidates:
            if page_type in candidate["page_types"]:
                select(candidate)
                break

    # Public traffic analytics are unavailable; internal inlinks are a defensible importance proxy.
    for candidate in sorted(
        candidates,
        key=lambda item: (
            -int(item["inlink_count"]),
            item["rank"]["depth"],
            item["rank"]["page_type_priority"],
            item["url"],
        ),
    ):
        select(candidate)

    return {
        "schema_version": "1.0",
        "status": "planned" if selected else "not_available",
        "max_pages": max_pages,
        "selected_count": len(selected),
        "candidate_count": len(candidates),
        "targets": [
            {key: value for key, value in candidate.items() if key != "crawl_page"}
            for candidate in selected
        ],
        "selection_note": (
            "Rendered/VLM targets are selected from public crawl evidence. "
            "Homepage/seed pages, GIGW-relevant page types, sitemap pages, "
            "shallow navigation pages and high internal-inlink pages are prioritized. "
            "Actual traffic analytics are not available from public crawling."
        ),
        "_selected_pages": [candidate["crawl_page"] for candidate in selected],
    }


def select_render_targets(crawl: dict[str, Any] | None, max_pages: int) -> list[dict[str, Any]]:
    """Select important completed crawl pages for browser rendering.

    The HTTP crawler may discover hundreds of URLs. VLM and rendered accessibility
    checks are slower, so this selector chooses a bounded, deterministic set with
    homepage and GIGW-relevant page types first.
    """

    return build_render_target_manifest(crawl, max_pages)["_selected_pages"]


def build_rendered_link_discovery_manifest(
    rendered_pages: list[dict[str, Any]] | None,
    crawl: dict[str, Any] | None,
) -> dict[str, Any]:
    crawled_urls = {
        url
        for page in (crawl or {}).get("pages") or []
        if isinstance(page, dict)
        for url in [_canonical_render_url(page.get("final_url") or page.get("requested_url"))]
        if url
    }
    rendered_links: dict[str, set[str]] = {}
    rendered_hosts = {
        (urlsplit(url).hostname or "").lower()
        for url in crawled_urls
        if url
    }
    for page in rendered_pages or []:
        if not isinstance(page, dict) or page.get("status") != "completed":
            continue
        page_url = _canonical_render_url(page.get("final_url") or page.get("requested_url"))
        for link in page.get("links") or []:
            target = _canonical_render_url(link.get("href"), page_url)
            if not target:
                continue
            rendered_links.setdefault(target, set()).add(page_url or "")

    rendered_only = sorted(set(rendered_links) - crawled_urls)
    internal_rendered_only = [
        url for url in rendered_only if (urlsplit(url).hostname or "").lower() in rendered_hosts
    ]
    external_rendered_only = [url for url in rendered_only if url not in internal_rendered_only]
    return {
        "schema_version": "1.0",
        "status": "collected" if rendered_pages else "not_available",
        "rendered_unique_link_count": len(rendered_links),
        "rendered_only_link_count": len(rendered_only),
        "internal_rendered_only_link_count": len(internal_rendered_only),
        "external_rendered_only_link_count": len(external_rendered_only),
        "internal_rendered_only_links": [
            {"url": url, "source_pages": sorted(rendered_links[url])}
            for url in internal_rendered_only[:1000]
        ],
        "external_rendered_only_links": [
            {"url": url, "source_pages": sorted(rendered_links[url])}
            for url in external_rendered_only[:500]
        ],
        "discovery_note": (
            "Rendered-only links expose routes that static HTTP parsing did not discover. "
            "They are preserved as crawl-scope evidence; a later bounded expansion pass may fetch "
            "eligible internal routes."
        ),
    }


def _screenshot_path(url: str, config: RenderConfig) -> Path | None:
    if not config.screenshot_dir or not config.capture_screenshot:
        return None
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return config.screenshot_dir / f"rendered_{digest}_{config.browser_engine}.png"


def _responsive_screenshot_path(url: str, viewport_name: str, config: RenderConfig) -> Path | None:
    if not config.screenshot_dir or not config.capture_screenshot or not config.capture_responsive_screenshots:
        return None
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return config.screenshot_dir / f"rendered_{digest}_{config.browser_engine}_{viewport_name}.png"


def _scenario_screenshot_path(url: str, scenario_name: str, config: RenderConfig) -> Path | None:
    if not config.screenshot_dir or not config.capture_screenshot or not config.capture_browser_scenarios:
        return None
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return config.screenshot_dir / f"rendered_{digest}_{config.browser_engine}_{scenario_name}.png"


def _validate_render_target(url: str, config: RenderConfig) -> tuple[bool, str | None, dict[str, Any]]:
    cleaned_url = url.strip()
    policy = evaluate_url_policy(cleaned_url, config.audit_mode)
    diagnostics: dict[str, Any] = {
        "url_policy": policy.to_dict(),
        "renderer": f"playwright.{config.browser_engine}",
    }
    if not policy.fetch_allowed:
        return False, policy.reason, diagnostics
    if config.validate_public_dns:
        dns_policy = evaluate_dns_policy(policy.hostname, config.audit_mode, config.dns_resolver)
        diagnostics["dns_policy"] = dns_policy.to_dict()
        if not dns_policy.fetch_allowed:
            return False, dns_policy.reason, diagnostics
    return True, None, diagnostics


def _bounded_accessibility_node(node: Any, max_nodes: int) -> dict[str, Any] | None:
    if not isinstance(node, dict) or max_nodes <= 0:
        return None
    remaining = max_nodes - 1
    bounded_children = []
    for child in node.get("children") or []:
        if remaining <= 0:
            break
        bounded_child = _bounded_accessibility_node(child, remaining)
        if bounded_child:
            bounded_children.append(bounded_child)
            remaining -= 1
    bounded = {
        key: value
        for key, value in node.items()
        if key in {"role", "name", "value", "description", "checked", "disabled", "expanded", "selected"}
    }
    if bounded_children:
        bounded["children"] = bounded_children
    return bounded


def _capture_layout_metrics(page: Any) -> dict[str, Any]:
    return page.evaluate(
        """() => ({
            viewport_width: window.innerWidth,
            viewport_height: window.innerHeight,
            document_scroll_width: document.documentElement.scrollWidth,
            document_scroll_height: document.documentElement.scrollHeight,
            body_scroll_width: document.body ? document.body.scrollWidth : 0,
            horizontal_overflow: document.documentElement.scrollWidth > window.innerWidth,
            visible_text_length: (document.body && document.body.innerText || '').trim().length,
            link_count: document.querySelectorAll('a[href]').length,
            form_count: document.querySelectorAll('form').length,
            button_count: document.querySelectorAll("button,input[type='button'],input[type='submit'],input[type='reset'],[role='button']").length,
            heading_count: document.querySelectorAll('h1,h2,h3,h4,h5,h6').length,
            image_count: document.querySelectorAll('img').length
        })"""
    )


def _capture_browser_scenarios(page: Any, url: str, config: RenderConfig, diagnostics: dict[str, Any]) -> list[dict[str, Any]]:
    if not config.capture_browser_scenarios:
        return []

    scenarios: list[dict[str, Any]] = []

    def capture(
        name: str,
        description: str,
        related_clauses: list[str],
        setup: Callable[[], None],
    ) -> None:
        try:
            page.reload(wait_until=config.wait_until, timeout=config.timeout_ms)
            page.set_viewport_size({"width": config.viewport_width, "height": config.viewport_height})
            page.emulate_media(media="screen")
            setup()
            screenshot_path = _scenario_screenshot_path(url, name, config)
            layout = _capture_layout_metrics(page)
            if screenshot_path:
                screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(screenshot_path), full_page=True, timeout=config.timeout_ms)
            scenarios.append(
                {
                    "name": name,
                    "status": "completed",
                    "description": description,
                    "related_gigw_clauses": related_clauses,
                    "screenshot_path": str(screenshot_path) if screenshot_path else None,
                    "layout": layout,
                    "scenario_note": (
                        "Scenario evidence was captured from an independently reloaded page baseline. "
                        "It supports clause judgement but does not replace complete device/browser/manual testing."
                    ),
                }
            )
        except Exception as error:  # noqa: BLE001 - one scenario failure must not discard the others.
            diagnostics.setdefault("browser_scenario_errors", {})[name] = str(error)
            scenarios.append(
                {
                    "name": name,
                    "status": "failed",
                    "description": description,
                    "related_gigw_clauses": related_clauses,
                    "error": str(error),
                    "scenario_note": (
                        "This independently captured scenario failed; other rendered evidence may still be usable."
                    ),
                }
            )

    capture(
        "print",
        "Print media emulation for A4/print-readiness review.",
        ["Q20"],
        lambda: page.emulate_media(media="print"),
    )
    capture(
        "text_resize_200",
        "Text resized to 200 percent for resize/reflow review.",
        ["A15", "A17"],
        lambda: page.add_style_tag(content="html { font-size: 200% !important; }"),
    )
    capture(
        "text_spacing",
        "WCAG text-spacing style mutation for loss/overflow review.",
        ["A19"],
        lambda: page.add_style_tag(
            content=(
                "* { line-height: 1.5 !important; letter-spacing: 0.12em !important; "
                "word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }"
            )
        ),
    )

    def disable_author_styles() -> None:
        page.evaluate(
            """() => {
                for (const sheet of Array.from(document.styleSheets)) {
                    try {
                        if (sheet.ownerNode) sheet.ownerNode.disabled = true;
                    } catch (_error) {}
                }
                for (const el of Array.from(document.querySelectorAll('[style]'))) {
                    el.removeAttribute('style');
                }
            }"""
        )

    capture(
        "css_disabled",
        "Author styles disabled as a CSS-off readability signal.",
        ["Q16"],
        disable_author_styles,
    )
    return scenarios


def _capture_with_playwright(url: str, config: RenderConfig, diagnostics: dict[str, Any]) -> RenderedPageEvidence:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return RenderedPageEvidence(
            requested_url=url,
            status="unavailable",
            error="Playwright is not installed. Install playwright and browser binaries to enable rendered-page evidence.",
            viewport={"width": config.viewport_width, "height": config.viewport_height},
            diagnostics=diagnostics,
        )

    screenshot_path = _screenshot_path(url, config)
    console_messages: list[dict[str, Any]] = []
    page_errors: list[str] = []
    blocked_requests: list[dict[str, str]] = []
    network_events: list[dict[str, Any]] = []
    try:
        with sync_playwright() as playwright:
            launch_attempts: list[dict[str, Any]] = []

            def launch_browser() -> tuple[Any, str]:
                candidates: list[tuple[str, Any, dict[str, Any]]] = [
                    (
                        f"{config.browser_engine}:bundled",
                        getattr(playwright, config.browser_engine),
                        {"headless": True},
                    )
                ]
                if config.browser_engine == "chromium":
                    chromium = getattr(playwright, "chromium")
                    candidates.extend(
                        [
                            ("chromium:system-msedge", chromium, {"headless": True, "channel": "msedge"}),
                            ("chromium:system-chrome", chromium, {"headless": True, "channel": "chrome"}),
                        ]
                    )

                last_error: Exception | None = None
                for label, browser_type, launch_options in candidates:
                    try:
                        browser_instance = browser_type.launch(**launch_options)
                    except PlaywrightError as error:
                        last_error = error
                        launch_attempts.append(
                            {
                                "label": label,
                                "status": "failed",
                                "error": str(error)[:1200],
                            }
                        )
                        continue
                    launch_attempts.append({"label": label, "status": "completed"})
                    diagnostics["browser_launch_attempts"] = launch_attempts
                    diagnostics["browser_launch_strategy"] = label
                    return browser_instance, label

                diagnostics["browser_launch_attempts"] = launch_attempts
                raise last_error or PlaywrightError("No browser launch candidate was available.")

            browser, launch_strategy = launch_browser()
            page = browser.new_page(
                viewport={"width": config.viewport_width, "height": config.viewport_height},
                user_agent=config.user_agent,
            )

            def _record_console(message: Any) -> None:
                if len(console_messages) >= config.max_console_messages:
                    return
                location = message.location or {}
                console_messages.append(
                    {
                        "type": message.type,
                        "text": message.text,
                        "url": location.get("url"),
                        "line_number": location.get("lineNumber"),
                        "column_number": location.get("columnNumber"),
                    }
                )

            def _record_page_error(error: Any) -> None:
                page_errors.append(str(error))

            def _record_response(response: Any) -> None:
                if len(network_events) >= config.max_network_events:
                    return
                request = response.request
                headers = response.headers or {}
                network_events.append(
                    {
                        "event": "response",
                        "url": response.url,
                        "method": request.method,
                        "resource_type": request.resource_type,
                        "status": response.status,
                        "ok": response.ok,
                        "content_type": headers.get("content-type"),
                        "content_length": headers.get("content-length"),
                        "from_service_worker": response.from_service_worker,
                    }
                )

            def _record_request_failed(request: Any) -> None:
                if len(network_events) >= config.max_network_events:
                    return
                network_events.append(
                    {
                        "event": "request_failed",
                        "url": request.url,
                        "method": request.method,
                        "resource_type": request.resource_type,
                        "failure": request.failure,
                    }
                )

            def _route_guard(route: Any) -> None:
                request = route.request
                if request.resource_type == "document":
                    policy = evaluate_url_policy(request.url, config.audit_mode)
                    if not policy.fetch_allowed:
                        blocked_requests.append({"url": request.url, "reason": policy.reason})
                        route.abort()
                        return
                    if config.validate_public_dns:
                        dns_policy = evaluate_dns_policy(
                            policy.hostname,
                            config.audit_mode,
                            config.dns_resolver,
                        )
                        if not dns_policy.fetch_allowed:
                            blocked_requests.append(
                                {
                                    "url": request.url,
                                    "reason": f"DNS safety check failed: {dns_policy.reason}",
                                }
                            )
                            route.abort()
                            return
                route.continue_()

            page.on("console", _record_console)
            page.on("pageerror", _record_page_error)
            page.on("response", _record_response)
            page.on("requestfailed", _record_request_failed)
            page.route("**/*", _route_guard)
            response = page.goto(url, wait_until=config.wait_until, timeout=config.timeout_ms)
            final_url = page.url
            final_policy = evaluate_url_policy(final_url, config.audit_mode)
            diagnostics["final_url_policy"] = final_policy.to_dict()
            if not final_policy.fetch_allowed:
                browser.close()
                return RenderedPageEvidence(
                    requested_url=url,
                    final_url=final_url,
                    status="blocked",
                    error=f"Rendered navigation ended at a blocked URL: {final_policy.reason}",
                    viewport={"width": config.viewport_width, "height": config.viewport_height},
                    diagnostics=diagnostics,
                )
            if config.validate_public_dns:
                final_dns_policy = evaluate_dns_policy(
                    final_policy.hostname,
                    config.audit_mode,
                    config.dns_resolver,
                )
                diagnostics["final_url_dns_policy"] = final_dns_policy.to_dict()
                if not final_dns_policy.fetch_allowed:
                    browser.close()
                    return RenderedPageEvidence(
                        requested_url=url,
                        final_url=final_url,
                        status="blocked",
                        error=f"Rendered navigation ended at a DNS-blocked URL: {final_dns_policy.reason}",
                        viewport={"width": config.viewport_width, "height": config.viewport_height},
                        diagnostics=diagnostics,
                    )

            html = page.content()
            signals = extract_html_signals(html)
            title = page.title()
            body_text = page.locator("body").inner_text(timeout=config.timeout_ms)
            links = page.eval_on_selector_all(
                "a[href]",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    href: el.href,
                    text: (el.innerText || '').trim(),
                    title: el.getAttribute('title'),
                    aria_label: el.getAttribute('aria-label'),
                    target: el.getAttribute('target'),
                    visible: !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length),
                    rect: (() => {
                        const rect = el.getBoundingClientRect();
                        return {
                            x: Math.round(rect.x),
                            y: Math.round(rect.y),
                            width: Math.round(rect.width),
                            height: Math.round(rect.height)
                        };
                    })(),
                    in_viewport: (() => {
                        const rect = el.getBoundingClientRect();
                        return rect.width > 0 && rect.height > 0 &&
                            rect.bottom >= 0 && rect.right >= 0 &&
                            rect.top <= window.innerHeight && rect.left <= window.innerWidth;
                    })()
                }))""",
                config.max_links,
            )
            images = page.eval_on_selector_all(
                "img",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    src: el.currentSrc || el.src,
                    alt: el.getAttribute('alt'),
                    title: el.getAttribute('title'),
                    width: el.naturalWidth || el.width,
                    height: el.naturalHeight || el.height
                }))""",
                config.max_images,
            )
            headings = page.eval_on_selector_all(
                "h1,h2,h3,h4,h5,h6",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    level: Number(el.tagName.substring(1)),
                    text: (el.innerText || '').trim(),
                    id: el.id || null
                }))""",
                config.max_dom_nodes,
            )
            landmarks = page.eval_on_selector_all(
                "main,nav,header,footer,aside,section,[role]",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    tag: el.tagName.toLowerCase(),
                    role: el.getAttribute('role'),
                    label: el.getAttribute('aria-label') || el.getAttribute('aria-labelledby'),
                    id: el.id || null
                }))""",
                config.max_dom_nodes,
            )
            buttons = page.eval_on_selector_all(
                "button,input[type='button'],input[type='submit'],input[type='reset'],[role='button']",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    tag: el.tagName.toLowerCase(),
                    text: (el.innerText || el.value || '').trim(),
                    aria_label: el.getAttribute('aria-label'),
                    disabled: Boolean(el.disabled || el.getAttribute('aria-disabled') === 'true')
                }))""",
                config.max_dom_nodes,
            )
            forms = page.eval_on_selector_all(
                "form",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    action: el.action || el.getAttribute('action'),
                    method: (el.method || 'get').toLowerCase(),
                    role: el.getAttribute('role'),
                    control_count: el.querySelectorAll('input,select,textarea,button').length,
                    unlabeled_control_count: Array.from(el.querySelectorAll('input:not([type=hidden]),select,textarea')).filter(control => {
                        const id = control.getAttribute('id');
                        const hasExplicit = id && document.querySelector(`label[for="${CSS.escape(id)}"]`);
                        const hasImplicit = Boolean(control.closest('label'));
                        return !(hasExplicit || hasImplicit || control.getAttribute('aria-label') || control.getAttribute('aria-labelledby') || control.getAttribute('title'));
                    }).length
                }))""",
                config.max_dom_nodes,
            )
            focusable_elements = page.eval_on_selector_all(
                FOCUSABLE_SELECTOR,
                """(els, limit) => els.slice(0, limit).map(el => ({
                    tag: el.tagName.toLowerCase(),
                    text: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 120),
                    href: el.href || null,
                    role: el.getAttribute('role'),
                    tabindex: el.getAttribute('tabindex'),
                    disabled: Boolean(el.disabled || el.getAttribute('aria-disabled') === 'true'),
                    visible: Boolean(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
                }))""",
                config.max_focusable_elements,
            )
            media_elements = page.eval_on_selector_all(
                "audio,video",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    tag: el.tagName.toLowerCase(),
                    src: el.currentSrc || el.src || null,
                    controls: Boolean(el.controls),
                    autoplay: Boolean(el.autoplay),
                    muted: Boolean(el.muted),
                    loop: Boolean(el.loop),
                    poster: el.poster || null,
                    sources: Array.from(el.querySelectorAll('source')).map(source => ({
                        src: source.src || source.getAttribute('src'),
                        type: source.getAttribute('type')
                    })),
                    tracks: Array.from(el.querySelectorAll('track')).map(track => ({
                        src: track.src || track.getAttribute('src'),
                        kind: track.kind || track.getAttribute('kind'),
                        srclang: track.srclang || track.getAttribute('srclang'),
                        label: track.label || track.getAttribute('label'),
                        default: Boolean(track.default)
                    }))
                }))""",
                config.max_dom_nodes,
            )
            live_regions = page.eval_on_selector_all(
                "[aria-live],[role='status'],[role='alert'],[role='log'],[role='timer'],[role='marquee'],[role='progressbar']",
                """(els, limit) => els.slice(0, limit).map(el => ({
                    tag: el.tagName.toLowerCase(),
                    id: el.id || null,
                    role: el.getAttribute('role'),
                    aria_live: el.getAttribute('aria-live'),
                    aria_atomic: el.getAttribute('aria-atomic'),
                    aria_relevant: el.getAttribute('aria-relevant'),
                    text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 240),
                    visible: Boolean(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
                }))""",
                config.max_dom_nodes,
            )
            regional_text_evidence = page.evaluate(
                """(limit) => {
                    const scriptRanges = [
                        ['Arabic', /[\\u0600-\\u06FF\\u0750-\\u077F\\u08A0-\\u08FF]/u],
                        ['Devanagari', /[\\u0900-\\u097F\\uA8E0-\\uA8FF]/u],
                        ['Bengali', /[\\u0980-\\u09FF]/u],
                        ['Gurmukhi', /[\\u0A00-\\u0A7F]/u],
                        ['Gujarati', /[\\u0A80-\\u0AFF]/u],
                        ['Odia', /[\\u0B00-\\u0B7F]/u],
                        ['Tamil', /[\\u0B80-\\u0BFF]/u],
                        ['Telugu', /[\\u0C00-\\u0C7F]/u],
                        ['Kannada', /[\\u0C80-\\u0CFF]/u],
                        ['Malayalam', /[\\u0D00-\\u0D7F]/u],
                        ['Sinhala', /[\\u0D80-\\u0DFF]/u],
                        ['Tibetan', /[\\u0F00-\\u0FFF]/u],
                        ['Ol Chiki', /[\\u1C50-\\u1C7F]/u],
                        ['Meetei Mayek', /[\\uABC0-\\uABFF]/u]
                    ];
                    const blockTags = new Set([
                        'P', 'LI', 'A', 'BUTTON', 'LABEL', 'OPTION', 'TD', 'TH',
                        'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'SPAN', 'DIV'
                    ]);
                    const candidates = Array.from(document.querySelectorAll('body *'))
                        .filter(el => blockTags.has(el.tagName))
                        .filter(el => {
                            const text = (el.innerText || '').trim();
                            if (!text || !scriptRanges.some(([, pattern]) => pattern.test(text))) return false;
                            const childHasRegionalText = Array.from(el.children).some(child => {
                                const childText = (child.innerText || '').trim();
                                return childText && scriptRanges.some(([, pattern]) => pattern.test(childText));
                            });
                            return !childHasRegionalText;
                        })
                        .slice(0, limit);
                    return candidates.map((el, index) => {
                        const text = (el.innerText || '').trim();
                        const style = getComputedStyle(el);
                        const rect = el.getBoundingClientRect();
                        const lineHeight = Number.parseFloat(style.lineHeight);
                        const lineCount = Number.isFinite(lineHeight) && lineHeight > 0
                            ? Math.max(1, Math.round(rect.height / lineHeight))
                            : null;
                        const scripts = scriptRanges
                            .filter(([, pattern]) => pattern.test(text))
                            .map(([name]) => name);
                        let declaredFontReady = null;
                        try {
                            declaredFontReady = document.fonts
                                ? document.fonts.check(style.font, text.slice(0, 100))
                                : null;
                        } catch (_error) {
                            declaredFontReady = null;
                        }
                        return {
                            sample_index: index + 1,
                            tag: el.tagName.toLowerCase(),
                            id: el.id || null,
                            lang: el.getAttribute('lang') || el.closest('[lang]')?.getAttribute('lang') || null,
                            scripts,
                            text: text.slice(0, 240),
                            text_length: text.length,
                            replacement_character_count: (text.match(/\\uFFFD/g) || []).length,
                            computed_font_family: style.fontFamily || null,
                            computed_font_size: style.fontSize || null,
                            computed_line_height: style.lineHeight || null,
                            computed_font_weight: style.fontWeight || null,
                            declared_font_ready: declaredFontReady,
                            width: Math.round(rect.width * 100) / 100,
                            height: Math.round(rect.height * 100) / 100,
                            line_count: lineCount,
                            visible: Boolean(rect.width || rect.height || el.getClientRects().length),
                            horizontal_overflow: el.scrollWidth > el.clientWidth + 1,
                            vertical_overflow: el.scrollHeight > el.clientHeight + 1,
                            clipped: ['hidden', 'clip'].includes(style.overflow)
                                && (el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1)
                        };
                    });
                }""",
                config.max_regional_text_samples,
            )
            dom_summary = page.evaluate(
                """() => ({
                    node_count: document.querySelectorAll('*').length,
                    heading_count: document.querySelectorAll('h1,h2,h3,h4,h5,h6').length,
                    link_count: document.querySelectorAll('a[href]').length,
                    image_count: document.querySelectorAll('img').length,
                    form_count: document.querySelectorAll('form').length,
                    button_count: document.querySelectorAll("button,input[type='button'],input[type='submit'],input[type='reset'],[role='button']").length,
                    focusable_count: document.querySelectorAll("a[href],button,input:not([type='hidden']),select,textarea,[tabindex]:not([tabindex='-1']),summary,[role='button'],[role='link'],iframe,audio[controls],video[controls]").length,
                    audio_count: document.querySelectorAll('audio').length,
                    video_count: document.querySelectorAll('video').length,
                    media_track_count: document.querySelectorAll('audio track,video track').length,
                    table_count: document.querySelectorAll('table').length,
                    iframe_count: document.querySelectorAll('iframe').length,
                    svg_count: document.querySelectorAll('svg').length,
                    fieldset_count: document.querySelectorAll('fieldset').length,
                    required_control_count: document.querySelectorAll('input[required],select[required],textarea[required],[aria-required="true"]').length,
                    invalid_control_count: document.querySelectorAll('[aria-invalid="true"]').length,
                    live_region_count: document.querySelectorAll('[aria-live],[role="status"],[role="alert"],[role="log"],[role="timer"],[role="marquee"],[role="progressbar"]').length,
                    status_region_count: document.querySelectorAll('[role="status"],[role="alert"],[aria-live]').length,
                    timer_region_count: document.querySelectorAll('[role="timer"]').length,
                    marquee_region_count: document.querySelectorAll('[role="marquee"],marquee').length,
                    progressbar_count: document.querySelectorAll('[role="progressbar"]').length,
                    meta_refresh_count: document.querySelectorAll('meta[http-equiv="refresh" i]').length,
                    aria_keyshortcuts_count: document.querySelectorAll('[aria-keyshortcuts]').length,
                    single_character_shortcut_count: Array.from(document.querySelectorAll('[aria-keyshortcuts]')).filter(el => {
                        const raw = (el.getAttribute('aria-keyshortcuts') || '').trim();
                        return raw.split(/\\s+/).some(token => /^[A-Za-z0-9\\p{P}\\p{S}]$/u.test(token));
                    }).length,
                    accesskey_count: document.querySelectorAll('[accesskey]').length,
                    keydown_handler_attribute_count: document.querySelectorAll('[onkeydown],[onkeypress],[onkeyup]').length,
                    role_application_count: document.querySelectorAll('[role="application"]').length,
                    countdown_text_candidate_count: ((document.body && document.body.innerText || '').match(/\\b(session|timeout|expires?|remaining|countdown|otp|captcha|minutes?|seconds?)\\b/gi) || []).length,
                    animated_gif_count: Array.from(document.querySelectorAll('img[src]')).filter(img => /\\.gif(\\?|#|$)/i.test(img.currentSrc || img.src || '')).length,
                    css_animation_count: Array.from(document.querySelectorAll('body *')).filter(el => {
                        const style = getComputedStyle(el);
                        return style.animationName && style.animationName !== 'none';
                    }).length,
                    rapid_animation_candidate_count: Array.from(document.querySelectorAll('body *')).filter(el => {
                        const style = getComputedStyle(el);
                        if (!style.animationName || style.animationName === 'none') return false;
                        const names = style.animationName.split(',');
                        const durations = style.animationDuration.split(',').map(value => value.trim());
                        const iterations = style.animationIterationCount.split(',').map(value => value.trim());
                        return names.some((name, index) => {
                            const durationValue = durations[index] || durations[0] || '0s';
                            const durationSeconds = durationValue.endsWith('ms')
                                ? Number.parseFloat(durationValue) / 1000
                                : Number.parseFloat(durationValue);
                            const iterationValue = iterations[index] || iterations[0] || '1';
                            const iterationCount = iterationValue === 'infinite'
                                ? Number.POSITIVE_INFINITY
                                : Number.parseFloat(iterationValue || '1');
                            return Number.isFinite(durationSeconds)
                                && durationSeconds > 0
                                && durationSeconds <= 0.34
                                && (iterationValue === 'infinite' || iterationCount >= 3);
                        });
                    }).length,
                    regional_text_sample_count: Array.from(document.querySelectorAll('body *')).filter(el => /[\\u0600-\\u06FF\\u0750-\\u077F\\u08A0-\\u0DFF\\u0F00-\\u0FFF\\u1C50-\\u1C7F\\uA8E0-\\uA8FF\\uABC0-\\uABFF]/u.test(el.innerText || '')).length,
                    document_language: document.documentElement.getAttribute('lang'),
                    viewport_width: window.innerWidth,
                    viewport_height: window.innerHeight
                })"""
            )
            if dom_summary.get("focusable_count", 0) > 0 and not focusable_elements:
                diagnostics["focusable_extraction_warning"] = (
                    "DOM selector counted focusable elements, but no serialized focusable evidence was returned."
                )
            if dom_summary.get("link_count", 0) > 0 and dom_summary.get("focusable_count", 0) == 0:
                diagnostics["focusable_selector_warning"] = (
                    "Rendered DOM contains links but the focusable selector found zero focusable elements."
                )
            performance = page.evaluate(
                """() => {
                    const nav = performance.getEntriesByType('navigation')[0];
                    if (!nav) return {};
                    return {
                        dom_content_loaded_ms: Math.round(nav.domContentLoadedEventEnd),
                        load_event_ms: Math.round(nav.loadEventEnd),
                        transfer_size: nav.transferSize || 0,
                        encoded_body_size: nav.encodedBodySize || 0,
                        decoded_body_size: nav.decodedBodySize || 0
                    };
                }"""
            )
            accessibility_snapshot = None
            if config.capture_accessibility_snapshot:
                try:
                    snapshot = page.accessibility.snapshot(interesting_only=False)
                    accessibility_snapshot = _bounded_accessibility_node(snapshot, config.max_dom_nodes)
                except Exception as error:  # noqa: BLE001 - accessibility snapshot is useful but optional evidence.
                    diagnostics["accessibility_snapshot_error"] = str(error)
            if screenshot_path:
                screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(screenshot_path), full_page=True, timeout=config.timeout_ms)
            external_accessibility_analysis = None
            if config.capture_external_accessibility:
                external_accessibility_analysis = run_axe_on_page(
                    page,
                    final_url,
                    AxeEngineConfig(source_path=config.axe_source_path),
                )
            safe_interaction_candidates = page.eval_on_selector_all(
                "summary,[aria-expanded],[role='tab']",
                """(els, limit) => els.slice(0, limit).map((el, index) => ({
                    index,
                    tag: el.tagName.toLowerCase(),
                    role: el.getAttribute('role'),
                    text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 120),
                    aria_expanded: el.getAttribute('aria-expanded'),
                    aria_controls: el.getAttribute('aria-controls'),
                    disabled: Boolean(el.disabled || el.getAttribute('aria-disabled') === 'true'),
                    visible: Boolean(el.offsetWidth || el.offsetHeight || el.getClientRects().length)
                }))""",
                config.max_safe_toggle_actions,
            )
            safe_toggle_results: list[dict[str, Any]] = []
            safe_locator = page.locator("summary,[aria-expanded],[role='tab']")
            safe_count = min(safe_locator.count(), config.max_safe_toggle_actions)
            for index in range(safe_count):
                candidate = safe_interaction_candidates[index] if index < len(safe_interaction_candidates) else {"index": index}
                if candidate.get("disabled") or not candidate.get("visible", True):
                    safe_toggle_results.append({**candidate, "status": "skipped"})
                    continue
                locator = safe_locator.nth(index)
                try:
                    before = locator.get_attribute("aria-expanded")
                    locator.click(timeout=min(config.timeout_ms, 3000))
                    after = locator.get_attribute("aria-expanded")
                    safe_toggle_results.append(
                        {
                            **candidate,
                            "status": "activated",
                            "aria_expanded_before": before,
                            "aria_expanded_after": after,
                        }
                    )
                except Exception as error:  # noqa: BLE001 - interaction failure is recorded as evidence.
                    safe_toggle_results.append({**candidate, "status": "failed", "error": str(error)})
            tab_sequence: list[dict[str, Any]] = []
            for step in range(config.max_tab_steps):
                page.keyboard.press("Tab")
                focused = page.evaluate(
                    f"""() => {{
                        const el = document.activeElement;
                        if (!el || el === document.body) return null;
                        const scope = el.closest("{FOCUS_COMPONENT_SELECTOR}");
                        return {{
                            tag: el.tagName.toLowerCase(),
                            id: el.id || null,
                            text: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 120),
                            href: el.href || null,
                            role: el.getAttribute('role'),
                            tabindex: el.getAttribute('tabindex'),
                            visible: Boolean(el.offsetWidth || el.offsetHeight || el.getClientRects().length),
                            focus_scope: scope ? {{
                                key: `${{scope.tagName.toLowerCase()}}#${{scope.id || ''}}[role=${{scope.getAttribute('role') || ''}}]`,
                                tag: scope.tagName.toLowerCase(),
                                id: scope.id || null,
                                role: scope.getAttribute('role'),
                                aria_modal: scope.getAttribute('aria-modal'),
                                accessible_name: (scope.getAttribute('aria-label') || '').trim().slice(0, 120)
                            }} : null
                        }};
                    }}"""
                )
                if not focused:
                    continue
                focused["step"] = step + 1
                tab_sequence.append(focused)
            focus_component_analysis = _analyze_focus_component_traversal(tab_sequence)
            interaction_trace = {
                "status": "completed",
                "safe_actions": ["keyboard_tab_traversal", "allowlisted_disclosure_and_tab_activation"],
                "safe_interaction_candidates": safe_interaction_candidates,
                "safe_toggle_results": safe_toggle_results,
                "tab_steps_requested": config.max_tab_steps,
                "tab_sequence": tab_sequence,
                "focus_component_analysis": focus_component_analysis,
                "unique_focus_targets": len(
                    {
                        (item.get("tag"), item.get("id"), item.get("href"), item.get("text"))
                        for item in tab_sequence
                    }
                ),
                "interaction_note": (
                    "Only non-destructive keyboard focus traversal was performed. "
                    "Only allowlisted disclosure/menu/tab controls were activated. "
                    "No forms were submitted and no unknown state-changing controls were activated. "
                    "Component-level trap candidates are bounded traversal signals, not confirmed failures."
                ),
            }
            responsive_snapshots: list[dict[str, Any]] = []
            if config.capture_responsive_screenshots:
                for viewport_name, width, height in config.responsive_viewports:
                    page.set_viewport_size({"width": width, "height": height})
                    responsive_path = _responsive_screenshot_path(url, viewport_name, config)
                    layout = page.evaluate(
                        """() => ({
                            viewport_width: window.innerWidth,
                            viewport_height: window.innerHeight,
                            document_scroll_width: document.documentElement.scrollWidth,
                            horizontal_overflow: document.documentElement.scrollWidth > window.innerWidth,
                            visible_text_length: (document.body.innerText || '').trim().length
                        })"""
                    )
                    if responsive_path:
                        responsive_path.parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(responsive_path), full_page=True, timeout=config.timeout_ms)
                    responsive_snapshots.append(
                        {
                            "name": viewport_name,
                            "viewport": {"width": width, "height": height},
                            "screenshot_path": str(responsive_path) if responsive_path else None,
                            "layout": layout,
                        }
                    )
            base_network_events = list(network_events[: config.max_network_events])
            browser_scenarios = _capture_browser_scenarios(page, url, config, diagnostics)
            status_code = response.status if response else None
            browser.close()
            return RenderedPageEvidence(
                requested_url=url,
                final_url=final_url,
                status="completed",
                title=title,
                language=signals.get("language"),
                text_sample=body_text[: config.max_text_chars],
                screenshot_path=str(screenshot_path) if screenshot_path else None,
                viewport={"width": config.viewport_width, "height": config.viewport_height},
                links=list(links),
                images=list(images),
                forms=list(forms),
                buttons=list(buttons),
                focusable_elements=list(focusable_elements),
                landmarks=list(landmarks),
                headings=list(headings),
                dom_summary=dict(dom_summary),
                accessibility_snapshot=accessibility_snapshot,
                console_messages=console_messages,
                page_errors=page_errors,
                performance=dict(performance),
                network_events=base_network_events,
                media_elements=list(media_elements),
                live_regions=list(live_regions),
                regional_text_evidence=list(regional_text_evidence),
                interaction_trace=interaction_trace,
                responsive_snapshots=responsive_snapshots,
                browser_scenarios=browser_scenarios,
                external_accessibility_analysis=external_accessibility_analysis,
                rendered_signals=signals,
                diagnostics={
                    **diagnostics,
                    "http_status_code": status_code,
                    "renderer": f"playwright.{config.browser_engine}",
                    "browser_launch_strategy": launch_strategy,
                    "blocked_requests": blocked_requests,
                },
            )
    except PlaywrightTimeoutError as error:
        return RenderedPageEvidence(
            requested_url=url,
            status="timeout",
            error=f"Rendered page capture exceeded {config.timeout_ms} ms: {error}",
            viewport={"width": config.viewport_width, "height": config.viewport_height},
            diagnostics=diagnostics,
        )
    except PlaywrightError as error:
        launch_attempts = diagnostics.get("browser_launch_attempts")
        if launch_attempts:
            error_message = (
                f"{error}\nBrowser launch attempts: "
                + "; ".join(
                    f"{attempt.get('label')}={attempt.get('status')}"
                    for attempt in launch_attempts
                )
            )
        else:
            error_message = str(error)
        return RenderedPageEvidence(
            requested_url=url,
            status="failed",
            error=error_message,
            viewport={"width": config.viewport_width, "height": config.viewport_height},
            diagnostics=diagnostics,
        )


def capture_rendered_page(
    url: str,
    config: RenderConfig | None = None,
    runner: RenderRunner | None = None,
) -> RenderedPageEvidence:
    """Capture rendered-page evidence without making it mandatory for audits.

    This is the adapter contract for future Playwright, accessibility engine,
    VLM screenshot and rendered-DOM checks. It is deliberately optional: if the
    runtime lacks Playwright, the caller receives an `unavailable` evidence
    object instead of breaking the HTTP crawler pipeline.
    """

    config = config or RenderConfig()
    cleaned_url = url.strip()
    allowed, error, diagnostics = _validate_render_target(cleaned_url, config)
    if not allowed:
        return RenderedPageEvidence(
            requested_url=cleaned_url,
            status="blocked",
            error=error,
            viewport={"width": config.viewport_width, "height": config.viewport_height},
            diagnostics=diagnostics,
        )
    if runner:
        return runner(cleaned_url, config)
    return _capture_with_playwright(cleaned_url, config, diagnostics)
