from app.accessibility.browser_evidence import build_clause_targeted_browser_evidence
from app.scanners.browser_checks import merge_browser_findings, run_browser_evidence_checks


def _rendered_page(**overrides: object) -> dict:
    page = {
        "status": "completed",
        "final_url": "https://example.gov.in/",
        "language": "en",
        "headings": [{"level": 1, "text": "Portal"}],
        "landmarks": [{"tag": "main", "role": "main"}],
        "forms": [],
        "media_elements": [],
        "interaction_trace": {
            "status": "completed",
            "tab_steps_requested": 30,
            "tab_sequence": [{"step": 1, "tag": "a", "text": "Home"}],
            "unique_focus_targets": 1,
            "safe_interaction_candidates": [],
            "safe_toggle_results": [],
        },
        "responsive_snapshots": [
            {
                "name": "mobile",
                "viewport": {"width": 390, "height": 844},
                "layout": {"horizontal_overflow": False},
            }
        ],
        "dom_summary": {"focusable_count": 1, "document_language": "en"},
        "performance": {"load_event_ms": 100},
        "page_errors": [],
        "console_messages": [],
        "browser_scenarios": [
            {
                "name": "print",
                "related_gigw_clauses": ["Q20"],
                "layout": {"horizontal_overflow": False, "visible_text_length": 100},
            },
            {
                "name": "text_resize_200",
                "related_gigw_clauses": ["A15", "A17"],
                "layout": {"horizontal_overflow": False, "visible_text_length": 100},
            },
            {
                "name": "text_spacing",
                "related_gigw_clauses": ["A19"],
                "layout": {"horizontal_overflow": False, "visible_text_length": 100},
            },
            {
                "name": "css_disabled",
                "related_gigw_clauses": ["Q16"],
                "layout": {"horizontal_overflow": False, "visible_text_length": 100},
            },
        ],
    }
    page.update(overrides)
    return page


def test_clean_browser_samples_keep_only_executed_scenario_passes() -> None:
    evidence = build_clause_targeted_browser_evidence([_rendered_page()])
    findings = run_browser_evidence_checks(evidence)

    assert {finding.clause_id for finding in findings} == {
        "Q15",
        "Q13",
        "Q16",
        "Q20",
        "A02",
        "A03",
        "A04",
        "A05",
        "A06",
        "A10",
        "A13",
        "A15",
        "A17",
        "A19",
        "A20",
        "A21",
        "A22",
        "A23",
        "A24",
        "A25",
        "A26",
        "A29",
        "A32",
        "A33",
        "A34",
        "A35",
        "A37",
        "A40",
        "A41",
        "A38",
        "A39",
        "A50",
    }
    by_clause = {finding.clause_id: finding for finding in findings}
    assert {
        clause_id
        for clause_id, finding in by_clause.items()
        if finding.status == "pass"
    } == {"Q16", "Q20", "A13", "A15", "A19", "A21", "A22", "A24", "A25", "A26", "A32", "A50"}
    assert all(
        finding.status in {"partial", "pass", "not_applicable"}
        for finding in findings
    )
    assert all(finding.evidence_locations for finding in findings)
    assert all(
        finding.manual_review_reason is None
        for finding in findings
        if finding.status == "pass"
    )


def test_complete_rendered_scope_allows_responsive_passes() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                responsive_snapshots=[
                    {
                        "name": "narrow_320",
                        "viewport": {"width": 320, "height": 640},
                        "layout": {"horizontal_overflow": False},
                    },
                    {
                        "name": "mobile",
                        "viewport": {"width": 390, "height": 844},
                        "layout": {"horizontal_overflow": False},
                    },
                ]
            )
        ]
    )
    evidence["summary"].update(
        {
            "completed_crawl_page_count": 1,
            "crawl_scope_exhausted": True,
            "all_completed_crawl_pages_rendered": True,
        }
    )

    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    assert by_clause["Q15"].status == "pass"
    assert by_clause["Q15"].metadata["complete_rendered_public_scope"] is True
    assert by_clause["A17"].status == "pass"
    assert by_clause["A17"].metadata["narrow_reflow_viewport_observed"] is True


def test_q13_reports_actual_single_engine_boundary() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [_rendered_page(diagnostics={"renderer": "playwright.chromium"})]
    )
    q13 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q13")

    assert q13.status == "partial"
    assert q13.manual_review_reason
    assert q13.metadata["observed_browser_engines"] == ["chromium"]
    assert q13.metadata["known_browser_engine_count"] == 1
    assert q13.metadata["cross_engine_layout_diff_completed"] is False
    assert "not yet been performed" in q13.evidence


def test_q13_does_not_count_failed_engine_attempt_as_completed_coverage() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(diagnostics={"renderer": "playwright.chromium"}),
            {
                "status": "failed",
                "requested_url": "https://example.gov.in/",
                "error": "Firefox executable is missing.",
                "diagnostics": {"renderer": "playwright.firefox"},
            },
        ]
    )
    q13 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q13")

    assert q13.metadata["attempted_browser_engines"] == ["chromium", "firefox"]
    assert q13.metadata["observed_browser_engines"] == ["chromium"]
    assert q13.metadata["unavailable_browser_engines"] == ["firefox"]
    assert q13.metadata["known_browser_engine_count"] == 1
    assert q13.metadata["cross_engine_potential_gap_page_count"] == 1
    assert q13.metadata["cross_engine_layout_diff_completed"] is False


def test_q13_reports_traceable_material_cross_engine_differences() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                text_sample="A" * 500,
                dom_summary={"node_count": 100, "link_count": 20, "document_language": "en"},
                diagnostics={"renderer": "playwright.chromium"},
            ),
            _rendered_page(
                text_sample="A" * 20,
                dom_summary={"node_count": 20, "link_count": 2, "document_language": "en"},
                responsive_snapshots=[
                    {
                        "name": "mobile",
                        "viewport": {"width": 390, "height": 844},
                        "layout": {"horizontal_overflow": True},
                    }
                ],
                diagnostics={"renderer": "playwright.firefox"},
            ),
        ]
    )
    q13 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q13")

    assert q13.status == "fail"
    assert q13.manual_review_reason is None
    assert q13.metadata["known_browser_engine_count"] == 2
    assert q13.metadata["cross_engine_layout_diff_completed"] is True
    assert q13.metadata["cross_engine_potential_gap_page_count"] == 1
    assert q13.metadata["cross_engine_material_difference_count"] >= 3
    assert "material difference" in q13.evidence


def test_q13_reports_regional_text_evidence_without_claiming_visual_equivalence() -> None:
    regional_sample = {
        "scripts": ["Devanagari"],
        "text": "भारत सरकार",
        "computed_font_family": "Noto Sans Devanagari",
        "declared_font_ready": True,
        "line_count": 1,
        "height": 20,
        "clipped": False,
        "horizontal_overflow": False,
        "vertical_overflow": False,
    }
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                regional_text_evidence=[regional_sample],
                diagnostics={"renderer": "playwright.chromium"},
            ),
            _rendered_page(
                regional_text_evidence=[regional_sample],
                diagnostics={"renderer": "playwright.firefox"},
            ),
        ]
    )
    q13 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q13")

    assert q13.status == "partial"
    assert q13.metadata["regional_text_sample_count"] == 2
    assert q13.metadata["regional_text_evidence_collected"] is True
    assert q13.metadata["regional_text_potential_gap_sample_count"] == 0
    assert "Visual equivalence" in q13.evidence


def test_q13_passes_clean_complete_cross_engine_scope() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                text_sample="A" * 500,
                dom_summary={"node_count": 100, "link_count": 20, "document_language": "en"},
                diagnostics={"renderer": "playwright.chromium"},
            ),
            _rendered_page(
                text_sample="A" * 500,
                dom_summary={"node_count": 100, "link_count": 20, "document_language": "en"},
                diagnostics={"renderer": "playwright.firefox"},
            ),
        ]
    )
    evidence["summary"].update(
        {
            "completed_crawl_page_count": 1,
            "crawl_scope_exhausted": True,
            "all_completed_crawl_pages_rendered": True,
        }
    )

    q13 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q13")

    assert q13.status == "pass"
    assert q13.manual_review_reason is None
    assert q13.metadata["complete_rendered_public_scope"] is True
    assert q13.metadata["complete_cross_engine_comparison_scope"] is True


def test_q13_reports_same_engine_regional_text_risk_even_without_cross_engine_difference() -> None:
    risky_sample = {
        "scripts": ["Devanagari"],
        "text": "भारत सरकार",
        "declared_font_ready": False,
        "line_count": 1,
        "height": 20,
        "clipped": False,
        "horizontal_overflow": False,
        "vertical_overflow": False,
    }
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                regional_text_evidence=[risky_sample],
                diagnostics={"renderer": "playwright.chromium"},
            ),
            _rendered_page(
                regional_text_evidence=[risky_sample],
                diagnostics={"renderer": "playwright.firefox"},
            ),
        ]
    )
    q13 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q13")

    assert q13.status == "partial"
    assert q13.metadata["cross_engine_material_difference_count"] == 0
    assert q13.metadata["regional_text_potential_gap_sample_count"] == 2
    assert "per-engine potential gap signal" in q13.evidence


def test_missing_rendered_language_is_a_traceable_failure() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [_rendered_page(language=None, dom_summary={"focusable_count": 1})]
    )
    findings = run_browser_evidence_checks(evidence)
    a38 = next(finding for finding in findings if finding.clause_id == "A38")

    assert a38.status == "fail"
    assert a38.confidence == 0.95
    assert a38.manual_review_reason is None
    assert a38.evidence_locations[0]["page_url"] == "https://example.gov.in/"
    assert a38.evidence_locations[0]["signal"] == "rendered_structure"


def test_css_disabled_zero_visible_text_is_a_traceable_failure() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                browser_scenarios=[
                    {
                        "name": "css_disabled",
                        "related_gigw_clauses": ["Q16"],
                        "layout": {"horizontal_overflow": False, "visible_text_length": 0},
                    }
                ]
            )
        ]
    )
    q16 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "Q16")

    assert q16.status == "fail"
    assert q16.manual_review_reason is None
    assert q16.evidence_locations[0]["signal"] == "browser_scenario:css_disabled"


def test_browser_scenario_layout_loss_is_traceable_failure_for_direct_scenario_clauses() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                browser_scenarios=[
                    {
                        "name": "print",
                        "related_gigw_clauses": ["Q20"],
                        "layout": {"horizontal_overflow": True, "visible_text_length": 100},
                    },
                    {
                        "name": "text_resize_200",
                        "related_gigw_clauses": ["A15", "A17"],
                        "layout": {"horizontal_overflow": True, "visible_text_length": 100},
                    },
                    {
                        "name": "text_spacing",
                        "related_gigw_clauses": ["A19"],
                        "layout": {"horizontal_overflow": True, "visible_text_length": 100},
                    },
                ]
            )
        ]
    )
    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    for clause_id in ("Q20", "A15", "A19"):
        assert by_clause[clause_id].status == "fail"
        assert by_clause[clause_id].manual_review_reason is None
    assert by_clause["A17"].status == "partial"


def test_browser_checks_promote_direct_rendered_layout_failures_but_keep_related_clauses_limited() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                responsive_snapshots=[
                    {
                        "name": "mobile",
                        "viewport": {"width": 390, "height": 844},
                        "layout": {"horizontal_overflow": True},
                    }
                ],
                media_elements=[
                    {
                        "tag": "audio",
                        "autoplay": True,
                        "muted": False,
                        "controls": False,
                        "tracks": [],
                    }
                ],
                interaction_trace={
                    "status": "completed",
                    "tab_steps_requested": 30,
                    "tab_sequence": [],
                    "unique_focus_targets": 0,
                    "safe_interaction_candidates": [],
                    "safe_toggle_results": [],
                },
                dom_summary={"focusable_count": 3, "document_language": "en"},
            )
        ]
    )
    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    assert by_clause["Q15"].status == "fail"
    assert by_clause["Q15"].manual_review_reason is None
    assert by_clause["A17"].status == "fail"
    assert by_clause["A13"].status == "fail"
    assert by_clause["A21"].status == "fail"
    assert by_clause["A22"].status == "partial"
    assert by_clause["A25"].status == "fail"
    assert by_clause["A29"].status == "partial"
    assert by_clause["A33"].status == "partial"
    assert by_clause["A10"].metadata["orientation_specific_test_pending"] is True
    assert by_clause["A02"].metadata["media_without_transcript_count"] == 1
    assert by_clause["A03"].metadata["video_without_captions_count"] == 0
    assert by_clause["A22"].metadata["potential_gap_page_count"] == 1
    assert by_clause["A13"].metadata["audible_autoplay_without_controls_count"] == 1
    assert by_clause["A25"].metadata["moving_media_without_controls_count"] == 1


def test_media_accessibility_clauses_surface_missing_caption_and_description_signals() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                media_elements=[
                    {
                        "tag": "video",
                        "src": "intro.mp4",
                        "controls": True,
                        "tracks": [],
                        "has_transcript_link_nearby": False,
                        "context": "Introductory video message",
                    },
                    {
                        "tag": "audio",
                        "src": "message.mp3",
                        "controls": True,
                        "tracks": [],
                        "has_transcript_link_nearby": False,
                        "context": "Audio message",
                    },
                ]
            )
        ]
    )
    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    assert by_clause["A02"].status == "fail"
    assert by_clause["A02"].metadata["media_without_transcript_count"] == 2
    assert by_clause["A02"].evidence_locations[0]["evidence_type"] == "rendered_media"
    assert by_clause["A03"].status == "fail"
    assert by_clause["A03"].metadata["video_without_captions_count"] == 1
    assert by_clause["A04"].status == "fail"
    assert by_clause["A04"].metadata["video_without_description_or_transcript_count"] == 1
    assert by_clause["A06"].status == "fail"
    assert by_clause["A06"].metadata["video_without_audio_description_signal_count"] == 1


def test_live_media_candidate_maps_to_a05_caption_review() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                media_elements=[
                    {
                        "tag": "video",
                        "src": "live-stream.mp4",
                        "controls": True,
                        "tracks": [],
                        "has_transcript_link_nearby": False,
                        "context": "Live webcast stream of the event",
                    }
                ]
            )
        ]
    )
    a05 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A05")

    assert a05.status == "fail"
    assert a05.metadata["live_media_candidate_count"] == 1
    assert a05.metadata["live_video_without_captions_count"] == 1
    assert "live-media candidate" in a05.evidence


def test_moving_content_candidate_maps_to_a25_pause_stop_review() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                media_elements=[
                    {
                        "tag": "video",
                        "src": "ticker.mp4",
                        "autoplay": True,
                        "loop": True,
                        "controls": False,
                        "muted": True,
                        "tracks": [],
                    }
                ]
            )
        ]
    )
    a25 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A25")

    assert a25.status == "fail"
    assert a25.metadata["moving_media_candidate_count"] == 1
    assert a25.metadata["moving_media_without_controls_count"] == 1
    assert "pause, stop, hide" in a25.fix


def test_shortcut_time_limit_and_flashing_candidates_map_to_a23_a24_a26() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                dom_summary={
                    "focusable_count": 1,
                    "document_language": "en",
                    "aria_keyshortcuts_count": 2,
                    "single_character_shortcut_count": 1,
                    "accesskey_count": 1,
                    "keydown_handler_attribute_count": 1,
                    "role_application_count": 1,
                    "meta_refresh_count": 1,
                    "timer_region_count": 1,
                    "countdown_text_candidate_count": 2,
                    "progressbar_count": 1,
                    "rapid_animation_candidate_count": 1,
                    "css_animation_count": 3,
                    "animated_gif_count": 1,
                    "marquee_region_count": 1,
                },
            )
        ]
    )
    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    assert by_clause["A23"].status == "partial"
    assert by_clause["A23"].metadata["single_character_shortcut_count"] == 1
    assert by_clause["A23"].evidence_locations[0]["signal"] == "keyboard_shortcuts"
    assert "single-character keyboard shortcut" in by_clause["A23"].evidence
    assert by_clause["A24"].metadata["meta_refresh_count"] == 1
    assert by_clause["A24"].metadata["timer_region_count"] == 1
    assert by_clause["A24"].evidence_locations[0]["signal"] == "time_limits"
    assert "time-limit candidates" in by_clause["A24"].evidence
    assert by_clause["A26"].metadata["rapid_animation_candidate_count"] == 1
    assert by_clause["A26"].metadata["frame_pixel_threshold_analysis_completed"] is False
    assert by_clause["A26"].evidence_locations[0]["signal"] == "flashing_content"


def test_status_message_regions_map_to_a50() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                dom_summary={
                    "focusable_count": 1,
                    "document_language": "en",
                    "invalid_control_count": 1,
                    "required_control_count": 1,
                    "live_region_count": 0,
                    "status_region_count": 0,
                },
                live_regions=[],
            )
        ]
    )
    a50 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A50")

    assert a50.status == "fail"
    assert a50.metadata["invalid_control_count"] == 1
    assert a50.metadata["live_region_count"] == 0
    assert a50.manual_review_reason is None


def test_a22_clean_bounded_traversal_does_not_overclaim_trap_free_components() -> None:
    evidence = build_clause_targeted_browser_evidence([_rendered_page()])
    a22 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A22")

    assert a22.status == "pass"
    assert a22.metadata["confirmed_focus_trap_count"] == 0
    assert a22.manual_review_reason is None
    assert "without an observed" in a22.evidence


def test_a22_surfaces_component_level_focus_trap_candidates_for_review() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                interaction_trace={
                    "status": "completed",
                    "tab_steps_requested": 30,
                    "tab_sequence": [
                        {"step": 1, "tag": "button", "id": "close"},
                        {"step": 2, "tag": "button", "id": "confirm"},
                    ],
                    "unique_focus_targets": 2,
                    "focus_component_analysis": {
                        "suspected_focus_trap_count": 1,
                        "suspected_focus_traps": [{"scope": {"role": "dialog", "id": "dialog"}}],
                    },
                },
                dom_summary={"focusable_count": 2, "document_language": "en"},
            )
        ]
    )
    a22 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A22")

    assert a22.status == "fail"
    assert a22.confidence == 0.86
    assert a22.metadata["suspected_focus_trap_count"] == 1
    assert "component-level focus-trap candidate" in a22.evidence


def test_keyboard_order_and_visible_focus_are_bounded_browser_findings() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                interaction_trace={
                    "status": "completed",
                    "tab_steps_requested": 30,
                    "tab_sequence": [
                        {"step": 1, "tag": "a", "text": "Home"},
                        {"step": 2, "tag": "button", "text": "Search"},
                        {"step": 3, "tag": "a", "text": "Contact"},
                    ],
                    "unique_focus_targets": 3,
                    "safe_interaction_candidates": [],
                    "safe_toggle_results": [],
                },
                dom_summary={"focusable_count": 3, "document_language": "en"},
            )
        ]
    )
    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    assert by_clause["A29"].status == "partial"
    assert by_clause["A29"].metadata["tab_step_count"] == 3
    assert by_clause["A33"].metadata["visual_focus_screenshot_review_required"] is True
    assert "does not prove" in by_clause["A29"].evidence


def test_safe_interaction_failures_map_to_context_gesture_and_pointer_clauses() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                interaction_trace={
                    "status": "completed",
                    "tab_steps_requested": 30,
                    "tab_sequence": [{"step": 1, "tag": "summary", "text": "Open menu"}],
                    "unique_focus_targets": 1,
                    "safe_interaction_candidates": [{"tag": "summary", "text": "Open menu"}],
                    "safe_toggle_results": [
                        {"tag": "summary", "text": "Open menu", "status": "failed", "error": "not visible"}
                    ],
                }
            )
        ]
    )
    by_clause = {
        finding.clause_id: finding
        for finding in run_browser_evidence_checks(evidence)
    }

    for clause_id in ("A20", "A34", "A35", "A37", "A40", "A41"):
        assert by_clause[clause_id].status == "fail"
        assert by_clause[clause_id].metadata["safe_interaction_failed_count"] == 1
        assert by_clause[clause_id].evidence_locations
        assert "failed allowlisted interaction" in by_clause[clause_id].evidence


def test_heading_label_structure_maps_to_a32_bounded_finding() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                headings=[{"level": 1, "text": ""}, {"level": 2, "text": "Services"}],
                forms=[{"action": "/apply", "unlabeled_control_count": 2}],
            )
        ]
    )
    a32 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A32")

    assert a32.status == "fail"
    assert a32.metadata["empty_heading_page_count"] == 1
    assert a32.metadata["missing_label_count"] == 2
    assert a32.manual_review_reason is None


def test_regional_text_language_candidates_map_to_a39() -> None:
    regional_sample = {
        "scripts": ["Devanagari"],
        "text": "भारत सरकार",
        "lang": None,
        "declared_font_ready": True,
        "clipped": False,
        "horizontal_overflow": False,
        "vertical_overflow": False,
        "replacement_character_count": 0,
    }
    evidence = build_clause_targeted_browser_evidence(
        [
            _rendered_page(
                regional_text_evidence=[regional_sample],
                diagnostics={"renderer": "playwright.chromium"},
            )
        ]
    )
    a39 = next(finding for finding in run_browser_evidence_checks(evidence) if finding.clause_id == "A39")

    assert a39.status == "fail"
    assert a39.metadata["regional_text_sample_count"] == 1
    assert a39.metadata["unlabeled_regional_sample_count"] == 1
    assert "without a local lang attribute" in a39.evidence


def test_merge_browser_findings_preserves_stronger_existing_final_result() -> None:
    evidence = build_clause_targeted_browser_evidence([_rendered_page()])
    browser_findings = run_browser_evidence_checks(evidence)
    merged = merge_browser_findings(
        [
            {
                "clause_id": "A38",
                "status": "pass",
                "evidence": "Primary page has lang.",
                "audit_mode": "readiness",
            },
            {
                "clause_id": "Q05",
                "status": "pass",
                "evidence": "Last updated found.",
            },
        ],
        browser_findings,
        audit_mode="official_pre_audit",
    )

    assert len([finding for finding in merged if finding["clause_id"] == "A38"]) == 1
    assert next(finding for finding in merged if finding["clause_id"] == "A38")["status"] == "pass"
    assert next(finding for finding in merged if finding["clause_id"] == "A38")["audit_mode"] == "readiness"
    assert any(finding["clause_id"] == "Q05" for finding in merged)


def test_merge_browser_findings_replaces_weaker_existing_bounded_result() -> None:
    evidence = build_clause_targeted_browser_evidence(
        [_rendered_page(language=None, dom_summary={"focusable_count": 1})]
    )
    browser_findings = run_browser_evidence_checks(evidence)
    merged = merge_browser_findings(
        [
            {
                "clause_id": "A38",
                "status": "partial",
                "evidence": "Static crawl saw a language on a different page.",
            }
        ],
        browser_findings,
        audit_mode="official_pre_audit",
    )

    a38 = next(finding for finding in merged if finding["clause_id"] == "A38")
    assert a38["status"] == "fail"
    assert a38["audit_mode"] == "official_pre_audit"
