from pathlib import Path

from app.core.enums import AuditMode
from app.crawler.rendered_evidence import (
    RenderConfig,
    RenderedPageEvidence,
    _analyze_focus_component_traversal,
    _capture_browser_scenarios,
    build_rendered_link_discovery_manifest,
    build_render_target_manifest,
    capture_rendered_page,
    select_render_targets,
)


def _focus_step(step: int, target_id: str, scope_key: str | None = None) -> dict:
    return {
        "step": step,
        "tag": "button",
        "id": target_id,
        "text": target_id,
        "focus_scope": (
            {"key": scope_key, "tag": "div", "id": "dialog", "role": "dialog"}
            if scope_key
            else None
        ),
    }


def test_focus_component_analysis_identifies_confined_repeated_cycle() -> None:
    analysis = _analyze_focus_component_traversal(
        [
            _focus_step(1, "open"),
            _focus_step(2, "close", "div#dialog[role=dialog]"),
            _focus_step(3, "confirm", "div#dialog[role=dialog]"),
            _focus_step(4, "close", "div#dialog[role=dialog]"),
            _focus_step(5, "confirm", "div#dialog[role=dialog]"),
        ]
    )

    assert analysis["suspected_focus_trap_count"] == 1
    assert analysis["suspected_focus_traps"][0]["confined_after_entry"] is True
    assert analysis["suspected_focus_traps"][0]["unique_focus_target_count"] == 2


def test_focus_component_analysis_does_not_flag_scope_that_is_exited() -> None:
    analysis = _analyze_focus_component_traversal(
        [
            _focus_step(1, "close", "div#dialog[role=dialog]"),
            _focus_step(2, "confirm", "div#dialog[role=dialog]"),
            _focus_step(3, "close", "div#dialog[role=dialog]"),
            _focus_step(4, "confirm", "div#dialog[role=dialog]"),
            _focus_step(5, "footer-link"),
        ]
    )

    assert analysis["component_scope_count"] == 1
    assert analysis["suspected_focus_trap_count"] == 0


def test_rendered_capture_blocks_unsafe_url_before_browser_launch() -> None:
    evidence = capture_rendered_page(
        "file:///secret",
        RenderConfig(audit_mode=AuditMode.READINESS),
    )

    assert evidence.status == "blocked"
    assert evidence.error
    assert evidence.diagnostics["url_policy"]["fetch_allowed"] is False


def test_rendered_capture_uses_injected_runner_after_policy_validation() -> None:
    def fake_runner(url: str, config: RenderConfig) -> RenderedPageEvidence:
        return RenderedPageEvidence(
            requested_url=url,
            final_url=url,
            status="completed",
            title="Rendered Portal",
            language="en",
            text_sample="Rendered body",
            viewport={"width": config.viewport_width, "height": config.viewport_height},
            links=[{"href": "https://example.gov.in/contact", "text": "Contact"}],
            images=[{"src": "https://example.gov.in/logo.png", "alt": "Logo"}],
            forms=[{"action": "https://example.gov.in/search", "unlabeled_control_count": 0}],
            buttons=[{"text": "Search", "disabled": False}],
            focusable_elements=[{"tag": "a", "text": "Contact", "visible": True}],
            landmarks=[{"tag": "main", "role": "main"}],
            headings=[{"level": 1, "text": "Rendered Portal"}],
            dom_summary={"focusable_count": 1, "heading_count": 1},
            accessibility_snapshot={"role": "WebArea", "name": "Rendered Portal"},
            console_messages=[{"type": "warning", "text": "Sample warning"}],
            page_errors=[],
            performance={"dom_content_loaded_ms": 120},
            network_events=[
                {
                    "event": "response",
                    "url": "https://example.gov.in/app.js",
                    "method": "GET",
                    "resource_type": "script",
                    "status": 200,
                }
            ],
            regional_text_evidence=[
                {
                    "scripts": ["Devanagari"],
                    "text": "भारत",
                    "computed_font_family": "Noto Sans Devanagari",
                    "declared_font_ready": True,
                    "clipped": False,
                }
            ],
            browser_scenarios=[
                {
                    "name": "print",
                    "layout": {"horizontal_overflow": False},
                    "related_gigw_clauses": ["Q20"],
                }
            ],
            rendered_signals={"has_contact_link": True},
            diagnostics={"runner": "fake"},
        )

    evidence = capture_rendered_page(
        "https://example.gov.in/",
        RenderConfig(
            audit_mode=AuditMode.READINESS,
            validate_public_dns=False,
            screenshot_dir=Path("outputs"),
        ),
        runner=fake_runner,
    )

    assert evidence.status == "completed"
    assert evidence.title == "Rendered Portal"
    assert evidence.links[0]["text"] == "Contact"
    evidence_dict = evidence.to_dict()
    assert evidence_dict["rendered_signals"]["has_contact_link"] is True
    assert evidence_dict["dom_summary"]["focusable_count"] == 1
    assert evidence_dict["accessibility_snapshot"]["role"] == "WebArea"
    assert evidence_dict["console_messages"][0]["type"] == "warning"
    assert evidence_dict["network_events"][0]["resource_type"] == "script"
    assert evidence_dict["regional_text_evidence"][0]["scripts"] == ["Devanagari"]
    assert evidence_dict["browser_scenarios"][0]["name"] == "print"


def test_rendered_capture_reports_unavailable_when_playwright_is_missing(monkeypatch) -> None:
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "playwright.sync_api":
            raise ImportError("No module named playwright")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    evidence = capture_rendered_page(
        "https://example.gov.in/",
        RenderConfig(
            audit_mode=AuditMode.READINESS,
            validate_public_dns=False,
        ),
    )

    assert evidence.status == "unavailable"
    assert "Playwright is not installed" in evidence.error


def test_render_config_rejects_invalid_bounds() -> None:
    try:
        RenderConfig(max_pages=0)
    except ValueError as error:
        assert "max_pages" in str(error)
    else:
        raise AssertionError("RenderConfig should reject max_pages=0")

    try:
        RenderConfig(timeout_ms=0)
    except ValueError as error:
        assert "timeout_ms" in str(error)
    else:
        raise AssertionError("RenderConfig should reject timeout_ms=0")

    try:
        RenderConfig(viewport_width=100)
    except ValueError as error:
        assert "viewport" in str(error)
    else:
        raise AssertionError("RenderConfig should reject tiny viewport dimensions")

    try:
        RenderConfig(browser_engine="internet-explorer")
    except ValueError as error:
        assert "browser_engine" in str(error)
    else:
        raise AssertionError("RenderConfig should reject unsupported browser engines")

    try:
        RenderConfig(max_regional_text_samples=-1)
    except ValueError as error:
        assert "max_regional_text_samples" in str(error)
    else:
        raise AssertionError("RenderConfig should reject negative regional text sample bounds")


def test_select_render_targets_prioritizes_gigw_relevant_pages() -> None:
    crawl = {
        "pages": [
            {
                "final_url": "https://example.gov.in/news",
                "status": "completed",
                "depth": 1,
                "source": "link",
                "signals": {"page_classification": {"page_types": ["content"]}},
            },
            {
                "final_url": "https://example.gov.in/contact",
                "status": "completed",
                "depth": 1,
                "source": "link",
                "signals": {"page_classification": {"page_types": ["contact"]}},
            },
            {
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "depth": 0,
                "source": "seed",
                "signals": {"page_classification": {"page_types": ["homepage"]}},
            },
            {
                "final_url": "https://example.gov.in/broken",
                "status": "failed",
                "depth": 1,
                "source": "link",
                "signals": {"page_classification": {"page_types": ["services"]}},
            },
        ]
    }

    targets = select_render_targets(crawl, max_pages=2)

    assert [target["final_url"] for target in targets] == [
        "https://example.gov.in/",
        "https://example.gov.in/contact",
    ]


def test_build_render_target_manifest_records_selection_reasons_and_inlinks() -> None:
    crawl = {
        "pages": [
            {
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "depth": 0,
                "source": "seed",
                "signals": {
                    "title": "Home",
                    "page_classification": {"primary_type": "homepage", "page_types": ["homepage"]},
                    "links": [
                        {"href": "/services", "text": "Services"},
                        {"href": "/services", "text": "Apply"},
                        {"href": "/contact", "text": "Contact"},
                    ],
                },
            },
            {
                "final_url": "https://example.gov.in/services",
                "status": "completed",
                "depth": 1,
                "source": "link",
                "signals": {
                    "title": "Services",
                    "page_classification": {"primary_type": "services", "page_types": ["services"]},
                    "links": [],
                },
            },
            {
                "final_url": "https://example.gov.in/contact",
                "status": "completed",
                "depth": 1,
                "source": "link",
                "signals": {
                    "title": "Contact",
                    "page_classification": {"primary_type": "contact", "page_types": ["contact"]},
                    "links": [],
                },
            },
        ]
    }

    manifest = build_render_target_manifest(crawl, max_pages=3)

    assert manifest["schema_version"] == "1.0"
    assert manifest["selected_count"] == 3
    assert manifest["targets"][0]["url"] == "https://example.gov.in/"
    assert "homepage" in manifest["targets"][0]["target_reasons"]
    services = next(target for target in manifest["targets"] if target["url"].endswith("/services"))
    assert services["inlink_count"] == 2
    assert "internal_inlinks:2" in services["target_reasons"]
    assert "_selected_pages" in manifest


def test_build_render_target_manifest_prefers_page_type_diversity_before_duplicate_types() -> None:
    crawl = {
        "pages": [
            {
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "depth": 0,
                "source": "seed",
                "signals": {
                    "page_classification": {"primary_type": "homepage", "page_types": ["homepage"]},
                    "links": [],
                },
            },
            {
                "final_url": "https://example.gov.in/contact",
                "status": "completed",
                "depth": 1,
                "source": "link",
                "signals": {
                    "page_classification": {"primary_type": "contact", "page_types": ["contact"]},
                    "links": [],
                },
            },
            {
                "final_url": "https://example.gov.in/contact/team",
                "status": "completed",
                "depth": 1,
                "source": "link",
                "signals": {
                    "page_classification": {"primary_type": "contact", "page_types": ["contact"]},
                    "links": [],
                },
            },
            {
                "final_url": "https://example.gov.in/about",
                "status": "completed",
                "depth": 2,
                "source": "link",
                "signals": {
                    "page_classification": {"primary_type": "about", "page_types": ["about"]},
                    "links": [],
                },
            },
        ]
    }

    manifest = build_render_target_manifest(crawl, max_pages=3)

    selected_urls = [target["url"] for target in manifest["targets"]]
    assert selected_urls == [
        "https://example.gov.in/",
        "https://example.gov.in/contact",
        "https://example.gov.in/about",
    ]


class _FakeScenarioPage:
    def __init__(self) -> None:
        self.reload_count = 0
        self.screenshots: list[str] = []
        self.media: list[str] = []
        self.styles: list[str] = []

    def reload(self, **_kwargs) -> None:
        self.reload_count += 1

    def set_viewport_size(self, _viewport) -> None:
        return None

    def emulate_media(self, media: str) -> None:
        self.media.append(media)

    def add_style_tag(self, content: str) -> None:
        self.styles.append(content)

    def evaluate(self, script: str):
        if "document_scroll_width" in script:
            return {
                "viewport_width": 1366,
                "viewport_height": 768,
                "document_scroll_width": 1366,
                "document_scroll_height": 1200,
                "body_scroll_width": 1366,
                "horizontal_overflow": False,
                "visible_text_length": 100,
                "link_count": 1,
                "form_count": 0,
                "button_count": 0,
                "heading_count": 1,
                "image_count": 1,
            }
        return None

    def screenshot(self, path: str, **_kwargs) -> None:
        Path(path).write_bytes(b"scenario")
        self.screenshots.append(path)


class _FailingTextResizePage(_FakeScenarioPage):
    def add_style_tag(self, content: str) -> None:
        if "font-size: 200%" in content:
            raise RuntimeError("style injection failed")
        super().add_style_tag(content)


def test_browser_scenarios_are_isolated_and_persist_individual_failures(tmp_path: Path) -> None:
    page = _FailingTextResizePage()
    diagnostics: dict = {}

    scenarios = _capture_browser_scenarios(
        page,
        "https://example.gov.in/",
        RenderConfig(
            validate_public_dns=False,
            screenshot_dir=tmp_path,
        ),
        diagnostics,
    )

    assert page.reload_count == 4
    assert [scenario["name"] for scenario in scenarios] == [
        "print",
        "text_resize_200",
        "text_spacing",
        "css_disabled",
    ]
    assert scenarios[0]["status"] == "completed"
    assert scenarios[1]["status"] == "failed"
    assert scenarios[2]["status"] == "completed"
    assert scenarios[3]["status"] == "completed"
    assert diagnostics["browser_scenario_errors"]["text_resize_200"] == "style injection failed"
    assert len(page.screenshots) == 3


def test_rendered_link_discovery_manifest_identifies_static_crawl_gaps() -> None:
    manifest = build_rendered_link_discovery_manifest(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "links": [
                    {"href": "https://example.gov.in/static"},
                    {"href": "/spa-only"},
                    {"href": "https://external.example/resource"},
                ],
            }
        ],
        {
            "pages": [
                {
                    "status": "completed",
                    "final_url": "https://example.gov.in/",
                },
                {
                    "status": "completed",
                    "final_url": "https://example.gov.in/static",
                },
            ]
        },
    )

    assert manifest["rendered_only_link_count"] == 2
    assert manifest["internal_rendered_only_link_count"] == 1
    assert manifest["internal_rendered_only_links"][0]["url"] == "https://example.gov.in/spa-only"
    assert manifest["external_rendered_only_link_count"] == 1
