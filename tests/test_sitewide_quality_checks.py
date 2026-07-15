from app.scanners.quality.sitewide import (
    check_q01_visual_identity,
    check_q02_ownership_information,
    check_q03_reproduced_document_sources,
    check_q05_homepage_last_updated,
    check_q06_downloadable_material_information,
    check_q07_required_attributes,
    check_q08_outdated_content_archival,
    check_q09_about_information,
    check_q10_contact_information,
    check_q11_feedback_mechanism,
    check_q12_national_portal_link,
    check_q14_help_link_coverage,
    check_q17_page_metadata,
    check_q18_minimum_content,
    check_q19_data_table_markup,
    check_q23_related_site_visual_consistency,
    check_q24_social_media_integration,
    check_q25_language_quality,
)


def _page(
    path: str,
    *,
    page_types: list[str] | None = None,
    links: list[dict] | None = None,
    **signals: object,
) -> dict:
    return {
        "status": "completed",
        "final_url": f"https://example.gov.in{path}",
        "signals": {
            "page_classification": {"page_types": page_types or ["content"]},
            "links": links or [],
            **signals,
        },
    }


def _audit(*pages: dict, exhausted: bool = False) -> dict:
    crawl = {"pages": list(pages)}
    if exhausted:
        crawl.update(
            {
                "status": "completed",
                "stop_reason": "queue_exhausted",
                "frontier_url_count": 0,
            }
        )
    return {"crawl": crawl}


def _audit_with_documents(*pages: dict, documents: list[dict], fetched_documents: list[dict]) -> dict:
    audit = _audit(*pages)
    audit["site_signals"] = {"document_inventory": documents}
    audit["document_fetch"] = {"documents": fetched_documents}
    return audit


def _with_vlm_inputs(audit: dict, *clause_ids: str) -> dict:
    audit["vlm_screenshot_manifest"] = {
        "status": "ready",
        "screenshot_input_count": 1,
        "screenshot_inputs": [
            {
                "input_id": "vlm_input_001",
                "page_url": "https://example.gov.in/",
                "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                "viewport_name": "desktop",
                "viewport": {"width": 1366, "height": 768},
                "page_types": ["homepage"],
                "status": "ready_for_vlm",
                "visual_clause_targets": [
                    {"clause_id": clause_id}
                    for clause_id in clause_ids
                ],
            }
        ],
    }
    return audit


def test_q01_passes_when_homepage_visual_identity_candidate_is_present() -> None:
    finding = check_q01_visual_identity(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                all_images=[
                    {
                        "src": "/assets/state-emblem.png",
                        "alt": "State Emblem of India",
                        "title": "Government emblem",
                    }
                ],
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["identity_candidate_count"] == 1
    assert finding.metadata["visual_prominence_verified"] is False
    assert finding.metadata["ratio_and_colour_verified"] is False
    assert finding.manual_review_reason is None


def test_q01_static_absence_is_not_final_failure_before_rendered_review() -> None:
    finding = check_q01_visual_identity(
        _audit(_page("/", page_types=["homepage"], all_images=[]))
    )

    assert finding.status == "partial"
    assert finding.metadata["identity_candidate_count"] == 0
    assert "static absence" in finding.manual_review_reason


def test_q01_uses_vlm_screenshot_manifest_as_visual_input_readiness() -> None:
    finding = check_q01_visual_identity(
        _with_vlm_inputs(
            _audit(_page("/", page_types=["homepage"], all_images=[])),
            "Q01",
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["ready_for_vlm"] is True
    assert finding.metadata["visual_input_count"] == 1
    assert finding.metadata["homepage_visual_input_count"] == 1
    assert any(location["evidence_type"] == "vlm_screenshot_input" for location in finding.evidence_locations)


def test_q02_maps_ownership_identity_text_candidates_per_page() -> None:
    finding = check_q02_ownership_information(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                title="Department of Example",
                header_text_sample="Government of India - Department of Example",
            ),
            _page(
                "/services",
                page_types=["services"],
                title="Citizen Services",
                footer_text_sample="Department of Example, Government of India",
            ),
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["pages_with_ownership_candidate_count"] == 2
    assert finding.metadata["standalone_context_verified"] is False
    assert finding.evidence_locations[0]["value"]["ownership_candidate_present"] is True


def test_q02_links_ownership_text_evidence_to_vlm_screenshot_inputs() -> None:
    finding = check_q02_ownership_information(
        _with_vlm_inputs(
            _audit(
                _page(
                    "/",
                    page_types=["homepage"],
                    title="Department of Example",
                    header_text_sample="Government of India - Department of Example",
                )
            ),
            "Q02",
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["ready_for_vlm"] is True
    assert finding.metadata["visual_input_count"] == 1
    assert "vlm_screenshot_inputs" in finding.metadata["current_evidence_depth"]
    assert any(location["signal"] == "q02_visual_input_ready" for location in finding.evidence_locations)


def test_q03_inventories_source_citation_signals_without_claiming_document_ownership() -> None:
    finding = check_q03_reproduced_document_sources(
        _audit(
            _page(
                "/reports",
                page_types=["content"],
                file_links=[
                    {
                        "href": "/docs/report.pdf",
                        "text": "Download reproduced report",
                        "context": "Source: National Data Portal",
                        "extension": "pdf",
                    }
                ],
            )
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["document_link_count"] == 1
    assert finding.metadata["document_links_with_source_citation_candidate_count"] == 1
    assert finding.metadata["non_department_ownership_verified"] is False
    assert finding.manual_review_reason


def test_q03_uses_extracted_document_text_when_available() -> None:
    finding = check_q03_reproduced_document_sources(
        _audit_with_documents(
            _page("/reports", page_types=["content"]),
            documents=[
                {
                    "document_id": "doc_report",
                    "url": "https://example.gov.in/docs/report.pdf",
                    "source_page_url": "https://example.gov.in/reports",
                    "extension": "pdf",
                    "link_text": "Annual report",
                }
            ],
            fetched_documents=[
                {
                    "document_id": "doc_report",
                    "url": "https://example.gov.in/docs/report.pdf",
                    "status": "fetched",
                    "content_extracted": True,
                    "extraction_status": "extracted",
                    "text_sample": "Annual report. Source: National Data Portal.",
                }
            ],
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["document_links_with_source_citation_candidate_count"] == 1
    assert finding.metadata["fetched_document_count"] == 1
    assert finding.metadata["content_extracted_document_count"] == 1
    assert "extracted_text" in finding.metadata["current_evidence_depth"]


def test_q06_checks_download_link_title_format_size_and_usage_instruction_metadata() -> None:
    finding = check_q06_downloadable_material_information(
        _audit(
            _page(
                "/forms",
                page_types=["content"],
                file_links=[
                    {
                        "href": "/docs/form.pdf",
                        "text": "Application form",
                        "extension": "pdf",
                        "format_hint": "PDF",
                        "size_text": "2 MB",
                        "usage_instruction_present": True,
                    },
                    {
                        "href": "/docs/notice.pdf",
                        "text": "Notice",
                        "extension": "pdf",
                        "usage_instruction_present": False,
                    },
                ],
            )
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["document_link_count"] == 2
    assert finding.metadata["complete_public_metadata_document_count"] == 1
    assert finding.metadata["metadata_gap_counts"]["size_present"] == 1
    assert finding.metadata["metadata_gap_counts"]["usage_instruction_present"] == 1


def test_q06_passes_when_exhausted_scope_has_complete_download_metadata() -> None:
    finding = check_q06_downloadable_material_information(
        _audit(
            _page(
                "/forms",
                page_types=["content"],
                file_links=[
                    {
                        "href": "/docs/form.pdf",
                        "text": "Application form",
                        "extension": "pdf",
                        "format_hint": "PDF",
                        "size_text": "2 MB",
                        "usage_instruction_present": True,
                    }
                ],
            ),
            exhausted=True,
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["document_link_count"] == 1
    assert finding.metadata["crawl_exhausted"] is True


def test_q06_not_applicable_when_exhausted_scope_has_no_downloads() -> None:
    finding = check_q06_downloadable_material_information(
        _audit(_page("/", page_types=["homepage"], file_links=[]), exhausted=True)
    )

    assert finding.status == "not_applicable"
    assert finding.metadata["document_link_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True


def test_q06_includes_safe_document_fetch_and_extraction_artifact_signals() -> None:
    finding = check_q06_downloadable_material_information(
        _audit_with_documents(
            _page("/forms", page_types=["content"]),
            documents=[
                {
                    "document_id": "doc_form",
                    "url": "https://example.gov.in/docs/form.pdf",
                    "source_page_url": "https://example.gov.in/forms",
                    "extension": "pdf",
                    "link_text": "Application form",
                    "format_hint": "PDF",
                    "size_text": "2 MB",
                    "usage_instruction_present": True,
                }
            ],
            fetched_documents=[
                {
                    "document_id": "doc_form",
                    "url": "https://example.gov.in/docs/form.pdf",
                    "status": "fetched",
                    "content_extracted": True,
                    "extraction_status": "extracted",
                    "detected_extension": "pdf",
                    "content_type_mismatch": False,
                    "text_artifact_path": "data/audit_artifacts/run/documents/doc_form.pdf.text.txt",
                    "extraction_metadata": {
                        "text_layer": {
                            "ocr_recommended": False,
                        }
                    },
                    "fetch_attempt_count": 1,
                }
            ],
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["document_content_fetched"] is True
    assert finding.metadata["fetched_document_count"] == 1
    assert finding.metadata["content_extracted_document_count"] == 1
    assert finding.metadata["content_type_mismatch_count"] == 0
    assert finding.evidence_locations[0]["metadata"]["text_artifact_path"].endswith(".text.txt")


def test_q07_screens_required_attributes_on_service_and_notice_pages() -> None:
    finding = check_q07_required_attributes(
        _audit(
            _page(
                "/scheme",
                page_types=["scheme", "services"],
                title="Citizen Benefit Scheme",
                language="en",
                visible_text_sample="Purpose of the scheme and procedure to apply. Eligibility details are listed.",
            ),
            _page(
                "/recruitment",
                page_types=["recruitment"],
                title="Recruitment Notice",
                language="en",
                visible_text_sample="Recruitment notice for posts. Apply online.",
            ),
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["candidate_page_count"] == 2
    assert finding.metadata["candidate_page_with_gap_count"] == 1
    assert finding.metadata["missing_validity_candidate_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("/recruitment")


def test_q07_clean_attribute_screening_still_requires_semantic_review() -> None:
    finding = check_q07_required_attributes(
        _audit(
            _page(
                "/recruitment",
                page_types=["recruitment"],
                title="Recruitment Notice",
                language="en",
                visible_text_sample="Purpose, procedure to apply, eligibility and last date are clearly listed.",
            )
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["candidate_page_with_gap_count"] == 0
    assert finding.metadata["semantic_attribute_quality_verified"] is False
    assert finding.manual_review_reason


def test_q07_passes_clean_attribute_screening_when_scope_is_exhausted() -> None:
    finding = check_q07_required_attributes(
        _audit(
            _page(
                "/recruitment",
                page_types=["recruitment"],
                title="Recruitment Notice",
                language="en",
                visible_text_sample="Purpose, procedure to apply, eligibility and last date are clearly listed.",
            ),
            exhausted=True,
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["candidate_page_with_gap_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True
    assert finding.metadata["semantic_attribute_quality_verified"] is True


def test_q07_not_applicable_when_exhausted_scope_has_no_candidate_pages() -> None:
    finding = check_q07_required_attributes(
        _audit(_page("/", page_types=["homepage"], title="Home"), exhausted=True)
    )

    assert finding.status == "not_applicable"
    assert finding.metadata["candidate_page_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True


def test_q08_fails_on_expired_time_sensitive_candidate_without_archive_signal() -> None:
    finding = check_q08_outdated_content_archival(
        {
            **_audit(
                _page(
                    "/tender",
                    page_types=["tender"],
                    title="Tender Notice",
                    visible_text_sample="Tender notice. Last date: 01 January 2026. Apply online.",
                )
            ),
            "audit_date": "2026-06-29",
        }
    )

    assert finding.status == "fail"
    assert finding.metadata["outdated_unarchived_page_count"] == 1
    assert finding.evidence_locations[0]["value"]["expired_date_count"] == 1


def test_q08_missing_expiry_signal_is_partial_not_final_failure() -> None:
    finding = check_q08_outdated_content_archival(
        {
            **_audit(
                _page(
                    "/news",
                    page_types=["news"],
                    title="Latest News",
                    visible_text_sample="News item about a department event.",
                )
            ),
            "audit_date": "2026-06-29",
        }
    )

    assert finding.status == "partial"
    assert finding.metadata["missing_expiry_signal_page_count"] == 1
    assert finding.manual_review_reason


def test_q08_passes_when_exhausted_scope_has_current_or_archived_time_sensitive_pages() -> None:
    finding = check_q08_outdated_content_archival(
        {
            **_audit(
                _page(
                    "/tender",
                    page_types=["tender"],
                    title="Tender Notice",
                    visible_text_sample="Tender notice. Last date: 01 January 2027. Apply online.",
                ),
                _page(
                    "/old-notice",
                    page_types=["news"],
                    title="Archived Notice",
                    visible_text_sample="Archived news item. Last date: 01 January 2026. This item is closed.",
                ),
                exhausted=True,
            ),
            "audit_date": "2026-06-29",
        }
    )

    assert finding.status == "pass"
    assert finding.metadata["candidate_page_count"] == 2
    assert finding.metadata["crawl_exhausted"] is True


def test_q08_not_applicable_when_exhausted_scope_has_no_time_sensitive_candidates() -> None:
    finding = check_q08_outdated_content_archival(
        _audit(_page("/", page_types=["homepage"], title="Home"), exhausted=True)
    )

    assert finding.status == "not_applicable"
    assert finding.metadata["candidate_page_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True


def test_q05_passes_only_with_parsed_date_on_confirmed_homepage() -> None:
    finding = check_q05_homepage_last_updated(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                has_last_updated=True,
                last_updated_dates=[
                    {
                        "label": "last updated",
                        "raw_date": "1 June 2026",
                        "normalized_date": "2026-06-01",
                    }
                ],
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["homepage_with_valid_last_updated_date_count"] == 1
    assert finding.evidence_locations[0]["page_url"] == "https://example.gov.in/"


def test_q05_missing_supported_homepage_date_remains_partial_for_rendered_or_format_review() -> None:
    finding = check_q05_homepage_last_updated(
        _audit(_page("/", page_types=["homepage"], has_last_updated=True, last_updated_dates=[]))
    )

    assert finding.status == "partial"
    assert finding.metadata["homepage_with_valid_last_updated_date_count"] == 0
    assert finding.manual_review_reason


def test_q05_does_not_use_date_from_non_homepage_as_homepage_evidence() -> None:
    finding = check_q05_homepage_last_updated(
        _audit(
            _page("/", page_types=["homepage"], last_updated_dates=[]),
            _page(
                "/news",
                page_types=["content"],
                last_updated_dates=[{"raw_date": "1 June 2026", "normalized_date": "2026-06-01"}],
            ),
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["homepage_with_valid_last_updated_date_count"] == 0


def test_q09_passes_when_about_page_or_link_is_observed() -> None:
    finding = check_q09_about_information(
        _audit(
            _page("/", page_types=["homepage"], has_about_link=True),
            _page("/about", page_types=["about"]),
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["about_page_count"] == 1
    assert finding.metadata["pages_with_about_link_count"] == 1
    assert finding.manual_review_reason is None


def test_q09_fails_when_homepage_has_no_about_signal() -> None:
    finding = check_q09_about_information(
        _audit(
            _page("/", page_types=["homepage"], links=[{"href": "/services", "text": "Services"}]),
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["homepage_with_about_link_count"] == 0


def test_q10_passes_when_contact_page_or_link_and_details_are_observed() -> None:
    finding = check_q10_contact_information(
        _audit(
            _page("/", page_types=["homepage"], has_contact_link=True),
            _page(
                "/contact",
                page_types=["contact"],
                email_count=2,
                phone_number_count=3,
            ),
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["contact_page_count"] == 1
    assert finding.metadata["homepage_with_contact_link_count"] == 1
    assert finding.metadata["contact_page_email_signal_count"] == 2
    assert finding.metadata["contact_page_phone_signal_count"] == 3
    assert finding.manual_review_reason is None


def test_q10_fails_when_homepage_has_no_contact_signal() -> None:
    finding = check_q10_contact_information(
        _audit(
            _page("/", page_types=["homepage"], links=[{"href": "/services", "text": "Services"}]),
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["homepage_with_contact_link_count"] == 0


def test_q11_detects_public_feedback_form_but_keeps_backend_boundary() -> None:
    finding = check_q11_feedback_mechanism(
        _audit(
            _page("/", page_types=["homepage"], has_feedback_link=True),
            _page("/feedback", page_types=["feedback"], form_count=1),
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["feedback_page_with_form_count"] == 1
    assert finding.metadata["backend_response_mechanism_verified"] is False
    assert finding.manual_review_reason


def test_q11_fails_when_homepage_has_no_feedback_signal() -> None:
    finding = check_q11_feedback_mechanism(
        _audit(
            _page("/", page_types=["homepage"], links=[{"href": "/services", "text": "Services"}]),
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["homepage_with_feedback_link_count"] == 0


def test_q12_fails_when_confirmed_homepage_has_no_national_portal_link() -> None:
    finding = check_q12_national_portal_link(
        _audit(_page("/", page_types=["homepage"], links=[]))
    )

    assert finding.status == "fail"
    assert finding.confidence == 0.94
    assert finding.metadata["homepage_missing_national_portal_link_count"] == 1


def test_q12_fails_when_national_portal_link_does_not_open_new_window() -> None:
    finding = check_q12_national_portal_link(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                links=[{"href": "https://www.india.gov.in/", "text": "National Portal"}],
            )
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["homepage_with_non_new_window_national_portal_link_count"] == 1


def test_q12_valid_link_and_target_remain_partial_until_prominence_review() -> None:
    finding = check_q12_national_portal_link(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                links=[
                    {
                        "href": "https://www.india.gov.in/",
                        "text": "National Portal",
                        "target": "_blank",
                    }
                ],
            )
        )
    )

    assert finding.status == "partial"
    assert finding.metadata["prominence_verified"] is False
    assert finding.manual_review_reason


def test_q12_passes_when_rendered_homepage_link_is_visible() -> None:
    audit = _audit(
        _page(
            "/",
            page_types=["homepage"],
            links=[
                {
                    "href": "https://www.india.gov.in/",
                    "text": "National Portal",
                    "target": "_blank",
                }
            ],
        )
    )
    audit["rendered_pages"] = [
        {
            "status": "completed",
            "requested_url": "https://example.gov.in/",
            "final_url": "https://example.gov.in/",
            "links": [
                {
                    "href": "https://www.india.gov.in/",
                    "text": "National Portal",
                    "target": "_blank",
                    "visible": True,
                    "in_viewport": True,
                    "rect": {"x": 20, "y": 20, "width": 150, "height": 24},
                }
            ],
        }
    ]

    finding = check_q12_national_portal_link(audit)

    assert finding.status == "pass"
    assert finding.metadata["prominence_verified"] is True
    assert finding.evidence_locations[0]["evidence_type"] == "rendered_link_visibility"


def test_q12_requires_confirmed_homepage_before_issuing_failure() -> None:
    finding = check_q12_national_portal_link(
        _audit(_page("/services", page_types=["services"], links=[]))
    )

    assert finding.status == "not_applicable"
    assert finding.metadata["homepage_page_count"] == 0


def test_q14_missing_help_candidate_is_final_failure_for_observed_page() -> None:
    finding = check_q14_help_link_coverage(
        _audit(
            _page("/", page_types=["homepage"], links=[{"href": "/faq", "text": "FAQ"}]),
            _page("/services", page_types=["services"], links=[]),
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["pages_without_help_link_candidate_count"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("/services")
    assert finding.manual_review_reason is None


def test_q14_fails_when_exhausted_crawl_has_no_help_signal_anywhere() -> None:
    finding = check_q14_help_link_coverage(
        _audit(
            _page("/", page_types=["homepage"], links=[{"href": "/services", "text": "Services"}]),
            _page("/services", page_types=["services"], links=[{"href": "/contact", "text": "Contact"}]),
            exhausted=True,
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["crawl_exhausted"] is True


def test_q14_passes_when_help_candidate_is_available_on_all_completed_pages() -> None:
    finding = check_q14_help_link_coverage(
        _audit(
            _page("/", page_types=["homepage"], links=[{"href": "/help", "text": "Help"}]),
            _page("/services", page_types=["services"], links=[{"href": "/help", "text": "Help"}]),
            exhausted=True,
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["pages_without_help_link_candidate_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True
    assert finding.manual_review_reason is None


def test_q17_fails_when_any_completed_page_lacks_required_metadata() -> None:
    finding = check_q17_page_metadata(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                title="Department",
                language="en",
                meta_description="Official department website",
                meta_keywords="department, services",
            ),
            _page(
                "/services",
                page_types=["services"],
                title="Services",
                language="en",
                meta_description=None,
                meta_keywords=None,
            ),
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["affected_page_count"] == 1
    assert finding.metadata["missing_signal_counts"]["meta_description"] == 1
    assert finding.metadata["missing_signal_counts"]["meta_keywords"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("/services")


def test_q17_complete_presence_passes_when_required_metadata_is_present() -> None:
    finding = check_q17_page_metadata(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                title="Department",
                language="en",
                meta_description="Official department website",
                meta_keywords="department, services",
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["affected_page_count"] == 0
    assert finding.manual_review_reason is None


def test_q17_passes_complete_metadata_when_scope_is_exhausted() -> None:
    finding = check_q17_page_metadata(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                title="Department",
                language="en",
                meta_description="Official department website",
                meta_keywords="department, services",
            ),
            exhausted=True,
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["affected_page_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True


def test_q18_passes_when_homepage_and_subsequent_page_minimum_signals_are_present() -> None:
    finding = check_q18_minimum_content(
        _audit(
            _page(
                "/",
                page_types=["homepage"],
                title="Department Portal",
                has_contact_link=True,
                has_search=True,
                has_sitemap_link=True,
                has_terms_link=True,
                header_text_sample="Department of Example",
            ),
            _page(
                "/services",
                page_types=["services"],
                title="Citizen Services",
                has_contact_link=True,
                has_terms_link=True,
                footer_text_sample="Department of Example",
                links=[{"href": "/", "text": "Home"}],
            ),
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["homepage_page_count"] == 1
    assert finding.metadata["subsequent_page_count"] == 1
    assert finding.metadata["page_with_observed_gap_count"] == 0
    assert finding.manual_review_reason is None
    checklists = [location["value"] for location in finding.evidence_locations]
    assert any(checklist["page_role"] == "homepage" for checklist in checklists)
    assert any(checklist.get("homepage_link_candidate_present") is True for checklist in checklists)


def test_q18_maps_direct_subsequent_page_gaps_to_exact_page() -> None:
    finding = check_q18_minimum_content(
        _audit(
            _page("/", page_types=["homepage"], title="Department Portal", has_contact_link=True),
            _page(
                "/services",
                page_types=["services"],
                title="Untitled",
                has_contact_link=False,
                links=[],
            ),
        )
    )

    assert finding.status == "fail"
    assert finding.manual_review_reason is None
    assert finding.metadata["page_with_observed_gap_count"] == 1
    assert finding.metadata["directly_missing_signal_counts"]["title_non_placeholder"] == 1
    assert finding.metadata["directly_missing_signal_counts"]["homepage_link_candidate_present"] == 1
    assert finding.evidence_locations[0]["page_url"].endswith("/services")


def test_q18_empty_or_fragment_link_is_not_a_homepage_link_candidate() -> None:
    finding = check_q18_minimum_content(
        _audit(
            _page(
                "/services",
                page_types=["services"],
                title="Services",
                has_contact_link=True,
                links=[{"href": "", "text": ""}, {"href": "#main", "text": "Skip"}],
            )
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["directly_missing_signal_counts"]["homepage_link_candidate_present"] == 1


def test_q19_fails_only_on_table_specific_axe_violation() -> None:
    audit = _audit(
        _page(
            "/services",
            table_count=1,
            tables=[{"header_cell_count": 1, "likely_layout_table": False}],
        )
    )
    audit["external_accessibility_analyses"] = [
        {
            "rules": [
                {
                    "rule_id": "td-has-header",
                    "engine": "axe-core",
                    "status": "violation",
                    "page_url": "https://example.gov.in/services",
                    "impact": "critical",
                    "nodes": [
                        {
                            "target": ["table.services"],
                            "failure_summary": "Data cells do not have associated headers.",
                        }
                    ],
                }
            ]
        }
    ]

    finding = check_q19_data_table_markup(audit)

    assert finding.status == "fail"
    assert finding.metadata["table_axe_violation_count"] == 1
    assert finding.evidence_locations[0]["selector"] == "table.services"


def test_q19_ignores_unrelated_axe_violation_and_keeps_bounded_table_result_partial() -> None:
    audit = _audit(
        _page(
            "/services",
            table_count=1,
            tables=[{"header_cell_count": 2, "likely_layout_table": False}],
        )
    )
    audit["external_accessibility_analyses"] = [
        {
            "rules": [
                {
                    "rule_id": "image-alt",
                    "engine": "axe-core",
                    "status": "violation",
                    "page_url": "https://example.gov.in/services",
                    "nodes": [],
                }
            ]
        }
    ]

    finding = check_q19_data_table_markup(audit)

    assert finding.status == "partial"
    assert finding.metadata["table_axe_violation_count"] == 0
    assert finding.metadata["observed_table_count"] == 1
    assert finding.manual_review_reason


def test_q19_passes_when_exhausted_scope_has_clean_table_engine_rules() -> None:
    audit = _audit(
        _page(
            "/services",
            table_count=1,
            tables=[{"header_cell_count": 2, "likely_layout_table": False}],
        ),
        exhausted=True,
    )
    audit["external_accessibility_analyses"] = [
        {
            "rules": [
                {
                    "rule_id": "td-has-header",
                    "engine": "axe-core",
                    "status": "pass",
                    "page_url": "https://example.gov.in/services",
                    "nodes": [],
                }
            ]
        }
    ]

    finding = check_q19_data_table_markup(audit)

    assert finding.status == "pass"
    assert finding.metadata["observed_table_count"] == 1
    assert finding.metadata["table_axe_rule_count"] == 1
    assert finding.metadata["crawl_exhausted"] is True


def test_q19_not_applicable_when_exhausted_scope_has_no_tables_and_clean_engine_rule() -> None:
    audit = _audit(_page("/", table_count=0, tables=[]), exhausted=True)
    audit["external_accessibility_analyses"] = [
        {
            "rules": [
                {
                    "rule_id": "td-has-header",
                    "engine": "axe-core",
                    "status": "pass",
                    "page_url": "https://example.gov.in/",
                    "nodes": [],
                }
            ]
        }
    ]

    finding = check_q19_data_table_markup(audit)

    assert finding.status == "not_applicable"
    assert finding.metadata["observed_table_count"] == 0
    assert finding.metadata["crawl_exhausted"] is True


def test_q19_no_observed_tables_does_not_claim_pass_or_not_applicable() -> None:
    finding = check_q19_data_table_markup(_audit(_page("/", table_count=0, tables=[])))

    assert finding.status == "partial"
    assert finding.metadata["observed_table_count"] == 0
    assert finding.manual_review_reason


def test_q23_requires_related_properties_for_cross_site_visual_consistency() -> None:
    finding = check_q23_related_site_visual_consistency(
        _with_vlm_inputs(_audit(_page("/", page_types=["homepage"])), "Q23")
    )

    assert finding.status == "not_applicable"
    assert finding.metadata["visual_input_count"] == 1
    assert finding.metadata["related_property_count"] == 0
    assert finding.metadata["ready_for_vlm"] is False
    assert finding.manual_review_reason is None


def test_q23_becomes_vlm_ready_when_related_properties_and_screenshots_exist() -> None:
    audit = _with_vlm_inputs(_audit(_page("/", page_types=["homepage"])), "Q23")
    audit["related_properties"] = [
        {"url": "https://service.example.gov.in/", "label": "Service portal"}
    ]

    finding = check_q23_related_site_visual_consistency(audit)

    assert finding.status == "partial"
    assert finding.metadata["visual_input_count"] == 1
    assert finding.metadata["related_property_count"] == 1
    assert finding.metadata["ready_for_vlm"] is True
    assert finding.metadata["cross_property_comparison_completed"] is False


def test_q24_passes_when_social_media_integration_candidates_are_observed() -> None:
    finding = check_q24_social_media_integration(
        _audit(
            _page(
                "/",
                social_link_count=2,
                social_links=[
                    {"href": "https://x.com/exampledept", "text": "X"},
                    {"href": "https://www.youtube.com/exampledept", "text": "YouTube"},
                ],
            )
        )
    )

    assert finding.status == "pass"
    assert finding.metadata["social_link_count"] == 2
    assert finding.metadata["official_profile_ownership_verified"] is False
    assert finding.manual_review_reason is None


def test_q24_can_fail_when_exhausted_scope_has_no_social_integration_candidate() -> None:
    finding = check_q24_social_media_integration(_audit(_page("/", social_link_count=0), exhausted=True))

    assert finding.status == "fail"
    assert finding.metadata["crawl_exhausted"] is True


def test_q25_flags_placeholder_and_junk_text_markers() -> None:
    finding = check_q25_language_quality(
        _audit(
            _page(
                "/draft",
                visible_text_sample="Lorem ipsum sample text!!!! This page is not ready.",
            )
        )
    )

    assert finding.status == "fail"
    assert finding.metadata["affected_page_count"] == 1
    assert finding.metadata["issue_candidate_count"] >= 2
    assert finding.metadata["spellcheck_dictionary_verified"] is False
    assert finding.evidence_locations[0]["signal"] == "language_quality_issue_candidates"


def test_q25_clean_marker_screening_passes_current_text_quality_gate() -> None:
    finding = check_q25_language_quality(
        _audit(_page("/", visible_text_sample="Official services are available for citizens."))
    )

    assert finding.status == "pass"
    assert finding.metadata["affected_page_count"] == 0
    assert finding.manual_review_reason is None
