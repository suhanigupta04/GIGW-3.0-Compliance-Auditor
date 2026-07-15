from app.scanners.accessibility.sitewide import (
    check_a01_text_alternatives,
    check_a09_sensory_characteristics,
    check_a12_colour_not_only_visual_means,
    check_a13_autoplay_audio_control,
    check_a16_images_of_text,
    check_a27_skip_navigation,
    check_a28_page_titles,
    check_a30_link_purpose,
    check_a31_multiple_ways,
    check_a32_heading_label_purpose,
    check_a38_default_language,
    check_a42_repeated_navigation_order,
    check_a43_consistent_component_identification,
    check_a44_input_errors_identified,
    check_a45_form_labels,
    check_a46_error_suggestions,
    check_a48_markup_unique_ids,
    check_a49_name_role_value,
    check_l08_under_construction_pages,
)


def _audit(*signals: dict) -> dict:
    return {
        "crawl": {
            "pages": [
                {
                    "status": "completed",
                    "final_url": f"https://example.gov.in/page-{index}",
                    "signals": page_signals,
                }
                for index, page_signals in enumerate(signals, start=1)
            ]
        }
    }


def _with_vlm_inputs(audit: dict, *clause_ids: str) -> dict:
    audit["vlm_screenshot_manifest"] = {
        "status": "ready",
        "screenshot_inputs": [
            {
                "input_id": "vlm_input_001",
                "page_url": "https://example.gov.in/page-1",
                "screenshot_path": "data/audit_artifacts/run/screenshots/page-1.png",
                "viewport_name": "desktop",
                "viewport": {"width": 1366, "height": 768},
                "page_types": ["content"],
                "status": "ready_for_vlm",
                "visual_clause_targets": [{"clause_id": clause_id} for clause_id in clause_ids],
            }
        ],
    }
    return audit


def _exhausted(audit: dict) -> dict:
    audit["crawl"].update(
        {
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "frontier_url_count": 0,
        }
    )
    return audit


def test_a09_fails_sensory_characteristic_instruction_candidates() -> None:
    finding = check_a09_sensory_characteristics(
        _audit(
            {
                "visible_text_sample": (
                    "To submit the form, click the red button on the right. "
                    "For help, select the large blue icon."
                )
            },
            {"visible_text_sample": "Use the Submit button to send the form."},
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["affected_page_count"] == 1
    assert finding.metadata["candidate_instruction_count"] == 2
    assert finding.metadata["semantic_context_verified"] is False
    assert finding.evidence_locations[0]["page_url"].endswith("page-1")
    assert finding.manual_review_reason is None


def test_a09_passes_when_no_sensory_instruction_candidates_are_detected() -> None:
    finding = check_a09_sensory_characteristics(
        _audit({"visible_text_sample": "Use the Submit application button to send the form."})
    )

    assert finding.status == "pass"
    assert finding.metadata["affected_page_count"] == 0
    assert finding.manual_review_reason is None


def test_a12_fails_colour_only_instruction_candidates_with_vlm_inputs() -> None:
    finding = check_a12_colour_not_only_visual_means(
        _with_vlm_inputs(
            _audit({"visible_text_sample": "Click the red button to continue."}),
            "A12",
        )
    )

    assert finding.status == "fail"
    assert finding.method == "vlm"
    assert finding.automation_level == "ai_assisted"
    assert finding.metadata["candidate_instruction_count"] == 1
    assert finding.metadata["visual_input_count"] == 1
    assert finding.metadata["ready_for_vlm"] is True
    assert finding.manual_review_reason is None


def test_a01_fails_when_images_have_no_alt_attribute() -> None:
    finding = check_a01_text_alternatives(
        _audit(
            {
                "image_count": 2,
                "images_missing_alt": 1,
                "images_empty_alt": 0,
                "all_images": [
                    {"src": "/banner.png", "alt": None},
                    {"src": "/logo.png", "alt": "Department logo"},
                ],
            }
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["images_missing_alt"] == 1
    assert finding.metadata["crawl_exhausted"] is False


def test_a01_passes_when_all_images_have_alt_attributes() -> None:
    finding = check_a01_text_alternatives(
        _audit(
            {
                "image_count": 2,
                "images_missing_alt": 0,
                "images_empty_alt": 1,
                "all_images": [
                    {"src": "/photo.png", "alt": "Office building"},
                    {"src": "/divider.png", "alt": ""},
                ],
            }
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["images_missing_alt"] == 0
    assert finding.manual_review_reason is None


def test_a16_fails_images_of_text_candidates_with_vlm_inputs() -> None:
    finding = check_a16_images_of_text(
        _with_vlm_inputs(
            _audit(
                {
                    "all_images": [
                        {"src": "/banner-text.png", "alt": "Scheme eligibility notice"},
                        {"src": "/photo.jpg", "alt": "Office building"},
                    ],
                    "image_count": 2,
                }
            ),
            "A16",
        )
    )

    assert finding.status == "fail"
    assert finding.method == "vlm"
    assert finding.metadata["image_text_candidate_count"] == 1
    assert finding.metadata["visual_input_count"] == 1
    assert finding.metadata["ocr_text_extracted_from_images"] is False
    assert finding.manual_review_reason is None


def test_a27_checks_every_completed_page_and_exact_target_validity() -> None:
    finding = check_a27_skip_navigation(
        _audit(
            {"has_skip_navigation": True, "skip_navigation_target_valid": True},
            {"has_skip_navigation": True, "skip_navigation_target_valid": False},
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["checked_page_count"] == 2
    assert finding.metadata["invalid_page_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("page-2")
    assert finding.manual_review_reason is None


def test_a27_clean_bounded_scope_remains_partial() -> None:
    finding = check_a27_skip_navigation(
        _audit(
            {"has_skip_navigation": True, "skip_navigation_target_valid": True},
            {"has_skip_navigation": True, "skip_navigation_target_valid": True},
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["checked_page_count"] == 2
    assert finding.metadata["crawl_exhausted"] is False


def test_a27_pass_requires_exhausted_crawl_scope() -> None:
    audit = _audit(
        {"has_skip_navigation": True, "skip_navigation_target_valid": True},
        {"has_skip_navigation": True, "skip_navigation_target_valid": True},
    )
    audit["crawl"].update(
        {"status": "completed", "stop_reason": "queue_exhausted", "frontier_url_count": 0}
    )

    finding = check_a27_skip_navigation(audit)

    assert finding.status == "pass"
    assert finding.metadata["crawl_exhausted"] is True


def test_a38_checks_language_across_every_completed_page() -> None:
    finding = check_a38_default_language(_audit({"language": "en"}, {"language": None}))

    assert finding.status == "fail"
    assert finding.metadata["missing_language_page_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("page-2")


def test_a38_clean_bounded_scope_remains_partial() -> None:
    finding = check_a38_default_language(_audit({"language": "en"}, {"language": "hi"}))

    assert finding.status == "partial"
    assert finding.metadata["observed_languages"] == ["en", "hi"]


def test_a38_pass_requires_exhausted_crawl_scope() -> None:
    audit = _audit({"language": "en"}, {"language": "hi"})
    audit["crawl"].update(
        {"status": "completed", "stop_reason": "queue_exhausted", "frontier_url_count": 0}
    )

    finding = check_a38_default_language(audit)

    assert finding.status == "pass"
    assert finding.metadata["crawl_exhausted"] is True


def test_a45_fails_when_any_crawled_form_control_lacks_a_label() -> None:
    finding = check_a45_form_labels(
        _audit(
            {"form_controls_missing_labels": 0, "forms": []},
            {"form_controls_missing_labels": 2, "forms": [{"controls_missing_labels": 2}]},
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["missing_label_count"] == 2
    assert finding.evidence_locations[0]["page_url"].endswith("page-2")


def test_a45_positive_signal_remains_partial_until_instruction_quality_review() -> None:
    finding = check_a45_form_labels(
        _audit(
            {"form_controls_missing_labels": 0, "forms": []},
            {"form_controls_missing_labels": 0, "forms": []},
        )
    )

    assert finding.status == "partial"
    assert finding.manual_review_reason


def test_a28_fails_on_missing_or_placeholder_titles() -> None:
    finding = check_a28_page_titles(
        _audit(
            {"title": "Department Services"},
            {"title": None},
            {"title": "Untitled"},
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["missing_title_page_count"] == 1
    assert finding.metadata["placeholder_title_page_count"] == 1
    assert len(finding.evidence_locations) == 2


def test_a28_repeated_titles_require_review_not_automatic_failure() -> None:
    finding = check_a28_page_titles(
        _audit(
            {"title": "Department Portal"},
            {"title": "Department Portal"},
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["duplicate_title_group_count"] == 1
    assert finding.manual_review_reason


def test_a28_clean_titles_stay_bounded_when_scope_is_not_exhausted() -> None:
    finding = check_a28_page_titles(
        _audit(
            {"title": "Department Portal"},
            {"title": "Contact the Department"},
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["missing_title_page_count"] == 0
    assert finding.manual_review_reason


def test_a28_passes_when_exhausted_scope_has_unique_non_placeholder_titles() -> None:
    finding = check_a28_page_titles(
        _exhausted(
            _audit(
                {"title": "Department Portal"},
                {"title": "Contact the Department"},
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["crawl_exhausted"] is True
    assert finding.metadata["duplicate_title_group_count"] == 0


def test_a31_pass_requires_exhausted_scope_search_and_secondary_way() -> None:
    audit = _audit(
        {"has_search": True, "has_sitemap_link": True, "has_nav": True, "link_count": 5},
        {"has_search": True, "has_sitemap_link": False, "has_nav": True, "link_count": 4},
    )
    audit["crawl"].update(
        {"status": "completed", "stop_reason": "queue_exhausted", "frontier_url_count": 0}
    )

    finding = check_a31_multiple_ways(audit)

    assert finding.status == "pass"
    assert finding.metadata["crawl_exhausted"] is True
    assert finding.metadata["secondary_way_count"] >= 1


def test_a31_fails_when_exhausted_scope_has_search_but_no_second_way() -> None:
    audit = _audit(
        {"has_search": True, "has_sitemap_link": False, "has_nav": False, "link_count": 1},
        {"has_search": True, "has_sitemap_link": False, "has_nav": False, "link_count": 1},
    )
    audit["crawl"].update(
        {"status": "completed", "stop_reason": "queue_exhausted", "frontier_url_count": 0}
    )

    finding = check_a31_multiple_ways(audit)

    assert finding.status == "fail"
    assert finding.metadata["secondary_way_count"] == 0


def test_a31_missing_search_stays_bounded_even_when_scope_exhausted() -> None:
    audit = _audit(
        {"has_search": True, "has_sitemap_link": True, "has_nav": True, "link_count": 5},
        {"has_search": False, "has_sitemap_link": True, "has_nav": True, "link_count": 5},
    )
    audit["crawl"].update(
        {"status": "completed", "stop_reason": "queue_exhausted", "frontier_url_count": 0}
    )

    finding = check_a31_multiple_ways(audit)

    assert finding.status == "partial"
    assert finding.metadata["pages_without_search_count"] == 1
    assert finding.manual_review_reason


def test_a13_fails_autoplay_audio_without_controls() -> None:
    finding = check_a13_autoplay_audio_control(
        _audit(
            {
                "media_elements": [
                    {"tag": "audio", "autoplay": True, "controls": False, "muted": False, "src": "/anthem.mp3"}
                ]
            }
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["uncontrolled_autoplay_audio_page_count"] == 1


def test_a13_no_autoplay_audio_remains_bounded_static_evidence() -> None:
    finding = check_a13_autoplay_audio_control(
        _audit({"media_elements": [{"tag": "audio", "autoplay": False, "controls": True}]})
    )

    assert finding.status == "partial"
    assert finding.metadata["autoplay_audio_page_count"] == 0
    assert finding.manual_review_reason


def test_a13_no_autoplay_audio_passes_when_scope_is_exhausted() -> None:
    finding = check_a13_autoplay_audio_control(
        _exhausted(_audit({"media_elements": [{"tag": "audio", "autoplay": False, "controls": True}]}))
    )

    assert finding.status == "pass"
    assert finding.metadata["autoplay_audio_page_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True
    assert finding.manual_review_reason is None


def test_a45_passes_labeled_form_controls_when_scope_is_exhausted() -> None:
    finding = check_a45_form_labels(
        _exhausted(
            _audit(
                {
                    "form_count": 1,
                    "form_control_count": 2,
                    "form_controls_missing_labels": 0,
                    "forms": [{"input_count": 2, "controls_missing_labels": 0}],
                }
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["form_control_count"] == 2
    assert finding.metadata["crawl_exhausted"] is True


def test_a45_not_applicable_when_exhausted_scope_has_no_forms() -> None:
    finding = check_a45_form_labels(
        _exhausted(
            _audit(
                {
                    "form_count": 0,
                    "form_control_count": 0,
                    "form_controls_missing_labels": 0,
                    "forms": [],
                }
            )
        )
    )

    assert finding.status == "not_applicable"
    assert finding.metadata["form_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True


def test_a45_clean_form_labels_stay_bounded_when_scope_is_not_exhausted() -> None:
    finding = check_a45_form_labels(
        _audit(
            {
                "form_count": 1,
                "form_control_count": 1,
                "form_controls_missing_labels": 0,
                "forms": [{"input_count": 1, "controls_missing_labels": 0}],
            }
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["form_control_count"] == 1
    assert finding.manual_review_reason


def test_a32_flags_heading_and_label_structure_candidates() -> None:
    finding = check_a32_heading_label_purpose(
        _audit(
            {
                "heading_structure": {"h1_count": 0, "level_skip_count": 1},
                "headings": [{"level": 3, "text": "Apply"}],
                "form_controls_missing_labels": 1,
            }
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["affected_page_count"] == 1
    assert finding.evidence_locations[0]["signal"] == "heading_label_structure"
    assert finding.manual_review_reason is None


def test_a32_keeps_heading_structure_only_candidates_bounded() -> None:
    finding = check_a32_heading_label_purpose(
        _audit(
            {
                "heading_structure": {"h1_count": 0, "level_skip_count": 1},
                "headings": [{"level": 3, "text": "Apply"}],
                "form_controls_missing_labels": 0,
            }
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["affected_page_count"] == 1
    assert finding.evidence_locations[0]["signal"] == "heading_label_structure"
    assert finding.manual_review_reason


def test_a32_fails_rendered_heading_label_failures() -> None:
    audit = _audit(
        {
            "heading_structure": {"h1_count": 1, "level_skip_count": 0},
            "headings": [{"level": 1, "text": "Services"}],
            "form_controls_missing_labels": 0,
        }
    )
    audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA06",
                "status": "fail",
                "evidence": "1 rendered button lacks an accessible name.",
                "related_gigw_clauses": ["A32", "A49"],
                "metadata": {"unnamed_count": 1},
            }
        ]
    }

    finding = check_a32_heading_label_purpose(audit)

    assert finding.status == "fail"
    assert finding.metadata["rendered_a32_check_count"] == 1
    assert finding.evidence_locations[0]["evidence_type"] == "rendered_accessibility_check"


def test_a32_rendered_warnings_remain_partial() -> None:
    audit = _audit(
        {
            "heading_structure": {"h1_count": 1, "level_skip_count": 0},
            "headings": [{"level": 1, "text": "Services"}],
            "form_controls_missing_labels": 0,
        }
    )
    audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA03",
                "status": "warning",
                "evidence": "1 rendered heading level skip was found.",
                "related_gigw_clauses": ["A07", "A32"],
                "metadata": {"skips": [{"from": 1, "to": 3}]},
            }
        ]
    }

    finding = check_a32_heading_label_purpose(audit)

    assert finding.status == "partial"
    assert finding.metadata["rendered_a32_check_count"] == 1
    assert finding.manual_review_reason


def test_a32_passes_clean_rendered_checks_when_scope_is_exhausted() -> None:
    audit = _exhausted(
        _audit(
            {
                "heading_structure": {"h1_count": 1, "level_skip_count": 0},
                "headings": [{"level": 1, "text": "Services"}],
                "form_controls_missing_labels": 0,
            }
        )
    )
    audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA02",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A32"],
                "metadata": {"h1_count": 1},
            },
            {
                "check_id": "RA03",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A32"],
                "metadata": {"skips": []},
            },
            {
                "check_id": "RA06",
                "status": "pass",
                "related_gigw_clauses": ["A32", "A49"],
                "metadata": {"unnamed_count": 0},
            },
        ]
    }

    finding = check_a32_heading_label_purpose(audit)

    assert finding.status == "pass"
    assert finding.metadata["rendered_a32_check_count"] == 3
    assert finding.metadata["crawl_exhausted"] is True


def test_a48_fails_duplicate_html_ids() -> None:
    finding = check_a48_markup_unique_ids(
        _audit({"duplicate_id_count": 1, "duplicate_ids": ["main"]})
    )

    assert finding.status == "fail"
    assert finding.metadata["duplicate_id_count"] == 1


def test_a48_passes_clean_exhausted_scope() -> None:
    finding = check_a48_markup_unique_ids(
        _exhausted(_audit({"duplicate_id_count": 0}, {"duplicate_id_count": 0}))
    )

    assert finding.status == "pass"
    assert finding.metadata["crawl_exhausted"] is True


def test_a48_clean_bounded_scope_remains_partial() -> None:
    finding = check_a48_markup_unique_ids(_audit({"duplicate_id_count": 0}))

    assert finding.status == "partial"
    assert finding.manual_review_reason


def test_a49_fails_static_programmatic_name_gaps() -> None:
    finding = check_a49_name_role_value(
        _audit(
            {
                "form_controls_missing_labels": 1,
                "iframes_missing_accessible_name_count": 1,
                "svg_missing_accessible_text_count": 0,
                "forms": [{"controls_missing_labels": 1}],
                "iframes": [{"src": "/map", "has_accessible_name": False}],
            }
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["affected_page_count"] == 1


def test_a49_fails_rendered_programmatic_name_gaps() -> None:
    audit = _audit(
        {
            "form_controls_missing_labels": 0,
            "iframes_missing_accessible_name_count": 0,
            "svg_missing_accessible_text_count": 0,
        }
    )
    audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA06",
                "status": "fail",
                "evidence": "1 rendered button lacks an accessible name.",
                "related_gigw_clauses": ["A32", "A49"],
                "metadata": {"unnamed_count": 1},
            }
        ]
    }

    finding = check_a49_name_role_value(audit)

    assert finding.status == "fail"
    assert finding.metadata["rendered_a49_check_count"] == 1
    assert finding.evidence_locations[0]["evidence_type"] == "rendered_accessibility_check"


def test_a49_passes_clean_rendered_checks_when_scope_is_exhausted() -> None:
    audit = _exhausted(
        _audit(
            {
                "form_controls_missing_labels": 0,
                "iframes_missing_accessible_name_count": 0,
                "svg_missing_accessible_text_count": 0,
            }
        )
    )
    audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA05",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A45", "A49"],
                "metadata": {"unlabeled_control_count": 0},
            },
            {
                "check_id": "RA06",
                "status": "pass",
                "related_gigw_clauses": ["A32", "A49"],
                "metadata": {"unnamed_count": 0},
            },
        ]
    }

    finding = check_a49_name_role_value(audit)

    assert finding.status == "pass"
    assert finding.metadata["rendered_a49_check_count"] == 2
    assert finding.metadata["crawl_exhausted"] is True


def test_a49_clean_rendered_checks_stay_partial_when_scope_is_capped() -> None:
    audit = _audit(
        {
            "form_controls_missing_labels": 0,
            "iframes_missing_accessible_name_count": 0,
            "svg_missing_accessible_text_count": 0,
        }
    )
    audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA05",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A45", "A49"],
                "metadata": {"unlabeled_control_count": 0},
            }
        ]
    }

    finding = check_a49_name_role_value(audit)

    assert finding.status == "partial"
    assert finding.metadata["rendered_a49_check_count"] == 1
    assert finding.manual_review_reason


def test_a30_fails_generic_link_text_candidates() -> None:
    finding = check_a30_link_purpose(
        _audit(
            {"generic_link_count": 0, "generic_links": []},
            {
                "generic_link_count": 1,
                "generic_links": [{"text": "Read more", "href": "/notice"}],
            },
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["generic_link_count"] == 1
    assert finding.metadata["affected_page_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("page-2")
    assert finding.manual_review_reason is None


def test_a30_fails_links_without_accessible_names() -> None:
    finding = check_a30_link_purpose(
        _audit(
            {
                "generic_link_count": 0,
                "generic_links": [],
                "unnamed_link_count": 1,
                "unnamed_links": [{"href": "/empty", "text": "", "aria_label": None, "title": None}],
            }
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["unnamed_link_count"] == 1
    assert finding.manual_review_reason is None


def test_l08_keyword_mention_without_placeholder_context_remains_partial() -> None:
    finding = check_l08_under_construction_pages(
        _audit(
            {
                "title": "Publishing Standards",
                "word_count": 400,
                "under_construction_indicators": ["under construction"],
            }
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["candidate_page_count"] == 1
    assert finding.metadata["confirmed_page_count"] == 0
    assert finding.manual_review_reason
    assert finding.manual_review_reason


def test_a30_passes_when_no_generic_or_unnamed_link_candidates_are_detected() -> None:
    finding = check_a30_link_purpose(
        _audit(
            {"generic_link_count": 0, "generic_links": []},
            {"generic_link_count": 0, "generic_links": []},
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["generic_link_count"] == 0
    assert finding.manual_review_reason is None


def test_a31_flags_pages_without_search_access() -> None:
    finding = check_a31_multiple_ways(
        _audit(
            {"has_search": True, "has_sitemap_link": True, "has_nav": True, "link_count": 8},
            {"has_search": False, "has_sitemap_link": False, "has_nav": True, "link_count": 5},
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["pages_without_search_count"] == 1
    assert finding.metadata["sitemap_signal_page_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("page-2")
    assert finding.evidence_locations[0]["signal"] == "multiple_ways_navigation"


def test_a31_search_and_secondary_way_remain_bounded_evidence() -> None:
    finding = check_a31_multiple_ways(
        _audit(
            {"has_search": True, "has_sitemap_link": True, "has_nav": True, "link_count": 8},
            {"has_search": True, "has_sitemap_link": False, "has_nav": True, "link_count": 5},
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["pages_without_search_count"] == 0
    assert finding.metadata["secondary_way_count"] == 2
    assert finding.manual_review_reason


def test_a42_flags_repeated_navigation_order_differences() -> None:
    finding = check_a42_repeated_navigation_order(
        _audit(
            {
                "links": [
                    {"href": "/", "text": "Home"},
                    {"href": "/services", "text": "Services"},
                    {"href": "/contact", "text": "Contact"},
                    {"href": "/help", "text": "Help"},
                ],
            },
            {
                "links": [
                    {"href": "/", "text": "Home"},
                    {"href": "/contact", "text": "Contact"},
                    {"href": "/services", "text": "Services"},
                    {"href": "/help", "text": "Help"},
                ],
            },
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["inconsistent_page_count"] == 1
    assert finding.metadata["comparable_page_count"] == 2
    assert finding.evidence_locations[0]["signal"] == "top_link_order"
    assert finding.manual_review_reason is None


def test_a42_clean_top_link_order_remains_bounded() -> None:
    finding = check_a42_repeated_navigation_order(
        _audit(
            {
                "links": [
                    {"href": "/", "text": "Home"},
                    {"href": "/services", "text": "Services"},
                    {"href": "/contact", "text": "Contact"},
                ],
            },
            {
                "links": [
                    {"href": "/", "text": "Home"},
                    {"href": "/services", "text": "Services"},
                    {"href": "/contact", "text": "Contact"},
                ],
            },
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["inconsistent_page_count"] == 0
    assert finding.manual_review_reason


def test_a42_passes_clean_top_link_order_when_scope_is_exhausted() -> None:
    finding = check_a42_repeated_navigation_order(
        _exhausted(
            _audit(
                {
                    "links": [
                        {"href": "/", "text": "Home"},
                        {"href": "/services", "text": "Services"},
                        {"href": "/contact", "text": "Contact"},
                    ],
                },
                {
                    "links": [
                        {"href": "/", "text": "Home"},
                        {"href": "/services", "text": "Services"},
                        {"href": "/contact", "text": "Contact"},
                    ],
                },
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["inconsistent_page_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True
    assert finding.manual_review_reason is None


def test_a43_fails_same_destination_accessible_name_inconsistency() -> None:
    finding = check_a43_consistent_component_identification(
        _audit(
            {"links": [{"href": "/apply", "text": "Apply online"}]},
            {"links": [{"href": "/apply", "text": "Start service request"}]},
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["inconsistent_destination_count"] == 1
    assert finding.evidence_locations[0]["signal"] == "same_destination_link_label"
    assert "same function" in finding.fix
    assert finding.manual_review_reason is None


def test_a43_passes_clean_same_destination_labels() -> None:
    finding = check_a43_consistent_component_identification(
        _audit(
            {"links": [{"href": "/apply", "text": "Apply online"}]},
            {"links": [{"href": "/apply", "text": "Apply online"}]},
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["inconsistent_destination_count"] == 0
    assert finding.manual_review_reason is None


def test_a44_flags_invalid_controls_without_description_evidence() -> None:
    finding = check_a44_input_errors_identified(
        _audit(
            {
                "forms": [
                    {
                        "input_count": 2,
                        "invalid_control_count": 2,
                        "described_control_count": 1,
                    }
                ]
            }
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["invalid_control_count"] == 2
    assert finding.metadata["described_control_count"] == 1
    assert finding.metadata["dynamic_form_probe_pending"] is True
    assert finding.evidence_locations[0]["signal"] == "invalid_form_controls"


def test_a44_form_presence_without_invalid_state_remains_bounded() -> None:
    finding = check_a44_input_errors_identified(
        _audit(
            {
                "forms": [
                    {
                        "input_count": 2,
                        "invalid_control_count": 0,
                        "described_control_count": 0,
                    }
                ]
            }
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["invalid_control_count"] == 0
    assert finding.metadata["dynamic_form_probe_pending"] is True
    assert finding.manual_review_reason


def test_a46_flags_weak_error_suggestion_evidence() -> None:
    finding = check_a46_error_suggestions(
        _audit(
            {
                "forms": [
                    {
                        "input_count": 2,
                        "invalid_control_count": 1,
                        "described_control_count": 0,
                    }
                ]
            }
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["affected_page_count"] == 1
    assert finding.metadata["dynamic_form_probe_pending"] is True
    assert "correction suggestions" in finding.fix


def test_a46_clean_static_form_state_remains_bounded() -> None:
    finding = check_a46_error_suggestions(
        _audit(
            {
                "forms": [
                    {
                        "input_count": 2,
                        "invalid_control_count": 0,
                        "described_control_count": 0,
                    }
                ]
            }
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["affected_page_count"] == 0
    assert finding.manual_review_reason


def test_l08_fails_on_confirmed_under_construction_page() -> None:
    finding = check_l08_under_construction_pages(
        _audit(
            {"under_construction_indicators": []},
            {"under_construction_indicators": ["coming soon"]},
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["confirmed_page_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("page-2")


def test_l08_clean_bounded_scope_remains_partial() -> None:
    finding = check_l08_under_construction_pages(
        _audit(
            {"under_construction_indicators": []},
            {"under_construction_indicators": []},
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["crawl_exhausted"] is False
    assert finding.manual_review_reason


def test_l08_clean_exhausted_scope_passes() -> None:
    audit = _audit(
        {"under_construction_indicators": []},
        {"under_construction_indicators": []},
    )
    audit["crawl"].update(
        {
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "frontier_url_count": 0,
        }
    )

    finding = check_l08_under_construction_pages(audit)

    assert finding.status == "pass"
    assert finding.manual_review_reason is None
    assert finding.metadata["crawl_exhausted"] is True
