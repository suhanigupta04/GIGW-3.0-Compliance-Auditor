from app.accessibility.browser_evidence import build_clause_targeted_browser_evidence


def test_browser_evidence_collects_clause_targeted_observations() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "language": "en",
                "headings": [{"level": 1, "text": "Portal"}],
                "landmarks": [{"tag": "main", "role": "main"}],
                "forms": [{"action": "/search", "unlabeled_control_count": 0}],
                "media_elements": [
                    {
                        "tag": "video",
                        "src": "https://example.gov.in/intro.mp4",
                        "controls": True,
                        "tracks": [{"kind": "captions", "src": "intro.vtt"}],
                    }
                ],
                "interaction_trace": {
                    "status": "completed",
                    "tab_steps_requested": 30,
                    "tab_sequence": [{"step": 1, "tag": "a", "text": "Home"}],
                    "unique_focus_targets": 1,
                    "safe_interaction_candidates": [{"tag": "summary", "text": "Menu"}],
                    "safe_toggle_results": [{"tag": "summary", "status": "activated"}],
                },
                "responsive_snapshots": [
                    {
                        "name": "mobile",
                        "layout": {"horizontal_overflow": False},
                    }
                ],
                "dom_summary": {"focusable_count": 1, "document_language": "en"},
                "performance": {"load_event_ms": 100},
                "page_errors": [],
                "console_messages": [],
                "diagnostics": {"renderer": "playwright.chromium"},
                "browser_scenarios": [
                    {
                        "name": "print",
                        "description": "Print scenario",
                        "related_gigw_clauses": ["Q20"],
                        "layout": {"horizontal_overflow": False, "visible_text_length": 120},
                    }
                ],
            }
        ]
    )

    assert evidence["status"] == "collected"
    assert evidence["summary"]["rendered_page_count"] == 1
    assert evidence["summary"]["observation_count"] == 13
    assert "Q13" in evidence["summary"]["related_clause_ids"]
    assert "L10" in evidence["summary"]["related_clause_ids"]
    assert "A17" in evidence["summary"]["related_clause_ids"]
    assert "A21" in evidence["summary"]["related_clause_ids"]
    assert "A23" in evidence["summary"]["related_clause_ids"]
    assert "A24" in evidence["summary"]["related_clause_ids"]
    assert "A26" in evidence["summary"]["related_clause_ids"]
    assert "A38" in evidence["summary"]["related_clause_ids"]
    assert "Q20" in evidence["summary"]["related_clause_ids"]
    assert "L04" in evidence["summary"]["related_clause_ids"]
    assert all(observation["limitation"] for observation in evidence["observations"])


def test_browser_evidence_marks_potential_gaps_without_final_compliance_claims() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "responsive_snapshots": [
                    {
                        "name": "mobile",
                        "layout": {"horizontal_overflow": True},
                    }
                ],
                "interaction_trace": {
                    "status": "completed",
                    "tab_sequence": [],
                    "unique_focus_targets": 0,
                    "safe_toggle_results": [{"status": "failed", "error": "not visible"}],
                },
                "dom_summary": {"focusable_count": 3},
                "media_elements": [
                    {
                        "tag": "audio",
                        "autoplay": True,
                        "muted": False,
                        "controls": False,
                        "tracks": [],
                    }
                ],
                "page_errors": ["TypeError"],
                "console_messages": [{"type": "error", "text": "Boom"}],
            }
        ]
    )

    assert evidence["summary"]["status_counts"]["potential_gap_observed"] >= 4
    assert "compliance judgements" in evidence["summary"]["evidence_note"]


def test_browser_evidence_surfaces_component_level_focus_trap_candidate() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/dialog",
                "interaction_trace": {
                    "status": "completed",
                    "tab_sequence": [{"step": 1, "tag": "button", "id": "close"}],
                    "unique_focus_targets": 1,
                    "focus_component_analysis": {
                        "suspected_focus_trap_count": 1,
                        "suspected_focus_traps": [{"scope": {"role": "dialog", "id": "dialog"}}],
                    },
                },
                "dom_summary": {"focusable_count": 2},
            }
        ]
    )

    keyboard = next(
        observation
        for observation in evidence["observations"]
        if observation["category"] == "keyboard_navigation"
    )
    assert keyboard["status"] == "potential_gap_observed"
    assert keyboard["signals"]["suspected_focus_trap_count"] == 1
    assert "component-level" in keyboard["summary"]


def test_browser_evidence_records_unavailable_engine_without_counting_it_as_tested() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "diagnostics": {"renderer": "playwright.chromium"},
            },
            {
                "status": "failed",
                "requested_url": "https://example.gov.in/",
                "error": "Firefox executable is missing.",
                "diagnostics": {"renderer": "playwright.firefox"},
            },
        ]
    )

    engine_observations = [
        observation
        for observation in evidence["observations"]
        if observation["category"] == "browser_engine_coverage"
    ]

    assert evidence["summary"]["attempted_render_count"] == 2
    assert evidence["summary"]["rendered_page_count"] == 1
    assert [observation["status"] for observation in engine_observations] == [
        "evidence_collected",
        "not_collected",
    ]


def test_browser_evidence_compares_only_matching_urls_across_engines() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "title": "Portal",
                "text_sample": "A" * 500,
                "dom_summary": {"node_count": 100, "link_count": 20},
                "diagnostics": {"renderer": "playwright.chromium"},
            },
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "title": "Portal",
                "text_sample": "A" * 500,
                "dom_summary": {"node_count": 100, "link_count": 20},
                "diagnostics": {"renderer": "playwright.firefox"},
            },
            {
                "status": "completed",
                "final_url": "https://example.gov.in/contact",
                "title": "Contact",
                "text_sample": "",
                "dom_summary": {"node_count": 0, "link_count": 0},
                "diagnostics": {"renderer": "playwright.webkit"},
            },
        ]
    )

    comparisons = [
        observation
        for observation in evidence["observations"]
        if observation["category"] == "cross_engine_comparison"
    ]

    assert len(comparisons) == 1
    assert evidence["summary"]["completed_render_count"] == 3
    assert evidence["summary"]["unique_rendered_page_count"] == 2
    assert comparisons[0]["page_url"] == "https://example.gov.in/"
    assert comparisons[0]["status"] == "evidence_collected"
    assert comparisons[0]["signals"]["difference_count"] == 0


def test_browser_evidence_records_material_cross_engine_difference() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "title": "Portal",
                "text_sample": "A" * 500,
                "dom_summary": {"node_count": 100, "link_count": 20},
                "responsive_snapshots": [
                    {"name": "mobile", "layout": {"horizontal_overflow": False}}
                ],
                "diagnostics": {"renderer": "playwright.chromium"},
            },
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "title": "Portal",
                "text_sample": "A" * 20,
                "dom_summary": {"node_count": 20, "link_count": 2},
                "responsive_snapshots": [
                    {"name": "mobile", "layout": {"horizontal_overflow": True}}
                ],
                "diagnostics": {"renderer": "playwright.firefox"},
            },
        ]
    )

    comparison = next(
        observation
        for observation in evidence["observations"]
        if observation["category"] == "cross_engine_comparison"
    )
    difference_types = {
        difference["type"]
        for difference in comparison["signals"]["differences"]
    }

    assert comparison["status"] == "potential_gap_observed"
    assert "major_visible_text_difference" in difference_types
    assert "major_dom_count_difference" in difference_types
    assert "responsive_overflow_difference" in difference_types


def test_browser_evidence_compares_matching_regional_text_layout_across_engines() -> None:
    common_sample = {
        "scripts": ["Devanagari"],
        "text": "भारत सरकार",
        "text_length": 10,
        "computed_font_family": "Noto Sans Devanagari",
        "declared_font_ready": True,
        "line_count": 1,
        "width": 100,
        "height": 20,
        "clipped": False,
        "horizontal_overflow": False,
        "vertical_overflow": False,
    }
    evidence = build_clause_targeted_browser_evidence(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/hi",
                "regional_text_evidence": [common_sample],
                "diagnostics": {"renderer": "playwright.chromium"},
            },
            {
                "status": "completed",
                "final_url": "https://example.gov.in/hi",
                "regional_text_evidence": [
                    {
                        **common_sample,
                        "computed_font_family": "sans-serif",
                        "line_count": 2,
                        "height": 42,
                        "clipped": True,
                    }
                ],
                "diagnostics": {"renderer": "playwright.firefox"},
            },
        ]
    )

    comparison = next(
        observation
        for observation in evidence["observations"]
        if observation["category"] == "cross_engine_comparison"
    )
    difference_types = {
        difference["type"]
        for difference in comparison["signals"]["differences"]
    }
    regional_observations = [
        observation
        for observation in evidence["observations"]
        if observation["category"] == "regional_text_rendering"
    ]

    assert comparison["signals"]["compared_metrics"]["shared_regional_text_sample_count"] == 1
    assert "regional_text_clipping_difference" in difference_types
    assert "regional_text_line_wrap_difference" in difference_types
    assert "regional_text_height_difference" in difference_types
    assert [observation["status"] for observation in regional_observations] == [
        "evidence_collected",
        "potential_gap_observed",
    ]
