from app.scanners.lifecycle.sitewide import (
    check_l01_information_architecture,
    check_l04_availability_performance,
    check_l06_device_platform_testing,
    check_l09_spelling_quality,
    check_l10_unicode_bilingual,
)


def _page(path: str, **signals: object) -> dict:
    return {
        "status": "completed",
        "final_url": f"https://example.gov.in{path}",
        "http_status_code": 200,
        "response_time_ms": signals.pop("response_time_ms", 250),
        "signals": signals,
    }


def _audit(*pages: dict, browser_evidence: dict | None = None) -> dict:
    audit = {"crawl": {"pages": list(pages)}}
    if browser_evidence is not None:
        audit["browser_evidence"] = browser_evidence
    return audit


def test_l01_fails_when_core_public_ia_signals_are_missing() -> None:
    finding = check_l01_information_architecture(
        _audit(
            _page(
                "/",
                has_nav=True,
                has_search=True,
                has_sitemap_link=True,
                page_classification={"page_types": ["homepage"]},
            ),
            _page(
                "/services",
                has_nav=True,
                has_search=False,
                has_sitemap_link=False,
                page_classification={"page_types": ["services"]},
            ),
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["pages_with_nav_count"] == 2
    assert finding.metadata["pages_with_sitemap_link_count"] == 1
    assert finding.manual_review_reason is None


def test_l04_fails_single_run_availability_and_performance_gaps() -> None:
    failed_page = {
        "status": "failed",
        "requested_url": "https://example.gov.in/down",
        "http_status_code": 503,
        "response_time_ms": 9000,
        "error": "HTTP status 503",
        "signals": {},
    }

    finding = check_l04_availability_performance(
        _audit(_page("/", response_time_ms=200), _page("/slow", response_time_ms=6000), failed_page)
    )

    assert finding.status == "fail"
    assert finding.metadata["failed_page_count"] == 1
    assert finding.metadata["slow_page_count"] == 1
    assert finding.manual_review_reason is None


def test_l06_maps_rendered_browser_device_sample() -> None:
    finding = check_l06_device_platform_testing(
        _audit(
            _page("/"),
            browser_evidence={
                "observations": [
                    {
                        "category": "browser_engine_coverage",
                        "status": "evidence_collected",
                        "page_url": "https://example.gov.in/",
                        "signals": {"browser_engine": "chromium"},
                    },
                    {
                        "category": "responsive_layout",
                        "status": "potential_gap_observed",
                        "page_url": "https://example.gov.in/",
                        "signals": {"overflow_viewports": ["mobile"]},
                    },
                ]
            },
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["completed_browser_engines"] == ["chromium"]
    assert finding.metadata["overflow_observation_count"] == 1


def test_l06_passes_clean_complete_rendered_public_scope() -> None:
    finding = check_l06_device_platform_testing(
        _audit(
            _page("/"),
            browser_evidence={
                "summary": {
                    "crawl_scope_exhausted": True,
                    "all_completed_crawl_pages_rendered": True,
                },
                "observations": [
                    {
                        "category": "browser_engine_coverage",
                        "status": "evidence_collected",
                        "page_url": "https://example.gov.in/",
                        "signals": {"browser_engine": "chromium"},
                    },
                    {
                        "category": "responsive_layout",
                        "status": "evidence_collected",
                        "page_url": "https://example.gov.in/",
                        "signals": {
                            "responsive_snapshots": [
                                {
                                    "name": "narrow_320",
                                    "viewport": {"width": 320, "height": 640},
                                    "layout": {"horizontal_overflow": False},
                                }
                            ],
                            "overflow_viewports": [],
                        },
                    },
                ],
            },
        )
    )

    assert finding.status == "pass"
    assert finding.manual_review_reason is None
    assert finding.metadata["complete_rendered_public_scope"] is True
    assert finding.metadata["overflow_observation_count"] == 0


def test_l09_fails_visible_text_spelling_candidates() -> None:
    finding = check_l09_spelling_quality(
        _audit(
            _page(
                "/",
                visible_text_sample="Offical goverment webiste informaton is available here.",
                title="Department Portal",
            )
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["candidate_count"] >= 4
    assert finding.metadata["candidate_page_count"] == 1
    assert finding.evidence_locations[0]["evidence_type"] == "visible_text_quality"
    observed = {
        candidate["observed"]
        for candidate in finding.evidence_locations[0]["value"]
        if candidate["type"] == "common_spelling_pattern"
    }
    assert {"offical", "goverment", "webiste", "informaton"}.issubset(observed)
    assert finding.manual_review_reason is None


def test_l09_clean_marker_screen_passes_current_spelling_gate() -> None:
    finding = check_l09_spelling_quality(
        _audit(
            _page(
                "/",
                visible_text_sample="Official government website information is available here.",
                title="Department Portal",
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["candidate_count"] == 0
    assert finding.metadata["language_specific_spellcheck_completed"] is False
    assert finding.manual_review_reason is None


def test_l10_fails_on_visible_junk_text_marker() -> None:
    finding = check_l10_unicode_bilingual(
        _audit(
            _page(
                "/hi",
                hindi_content_present=True,
                language_link_count=1,
                visible_text_sample="\u00e0\u00a4\u00b9\u00e0\u00a4\u00bf\u00e0\u00a4\u00a8",
            )
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["junk_text_page_count"] == 1


def test_l10_passes_when_clean_language_signals_are_observed() -> None:
    finding = check_l10_unicode_bilingual(
        _audit(
            _page(
                "/hi",
                hindi_content_present=True,
                language_link_count=2,
                language_links=[{"href": "/en", "hreflang": "en"}],
                visible_text_sample="\u0939\u093f\u0928\u094d\u0926\u0940",
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["hindi_page_count"] == 1
    assert finding.manual_review_reason is None
