from app.evidence.graph import build_evidence_graph


def _crawl() -> dict:
    return {
        "requested_url": "https://example.gov.in/",
        "status": "partial",
        "stop_reason": "max_pages_reached",
        "discovered_url_count": 4,
        "frontier_url_count": 1,
        "limits_reached": ["max_pages"],
        "crawl_duration_seconds": 1.5,
        "page_status_counts": {"completed": 1},
        "robots": {"status": "loaded"},
        "sitemap_urls": ["https://example.gov.in/sitemap.xml"],
        "skipped_urls": [
            {
                "url": "https://example.gov.in/calendar?month=2",
                "reason": "Query variant limit reached for this path.",
                "source": "link",
                "depth": 1,
                "parent_url": "https://example.gov.in/",
            }
        ],
        "pages": [
            {
                "requested_url": "https://example.gov.in/",
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "depth": 0,
                "source": "seed",
                "http_status_code": 200,
                "content_type": "text/html",
                "headers": {"strict-transport-security": "max-age=31536000"},
                "signals": {
                    "title": "Example Department",
                    "visible_text_sample": "Welcome to Example Department. Last updated on 1 June 2026.",
                    "page_classification": {
                        "primary_type": "homepage",
                        "page_types": ["homepage"],
                        "confidence": 0.95,
                        "evidence": ["URL path is root."],
                    },
                    "page_fingerprint": {
                        "content_fingerprint": "abc",
                        "template_fingerprint": "def",
                        "canonical_path": "/",
                        "fingerprint_basis": {"title": "example department"},
                    },
                    "document_links": [
                        {
                            "document_id": "doc_123",
                            "url": "https://example.gov.in/docs/report.pdf",
                            "source_page_url": "https://example.gov.in/",
                            "extension": "pdf",
                            "document_type": "pdf",
                            "link_text": "Annual Report",
                        }
                    ],
                    "has_last_updated": True,
                    "link_count": 1,
                    "image_count": 1,
                    "images_missing_alt": 0,
                    "email_count": 1,
                    "phone_number_count": 1,
                    "document_link_count": 1,
                    "social_link_count": 1,
                    "language_link_count": 1,
                    "policy_link_count": 1,
                    "has_header": True,
                    "has_footer": True,
                    "has_nav": True,
                    "has_main_landmark": True,
                    "links": [{"href": "/contact", "text": "Contact"}],
                    "all_images": [{"src": "/logo.png", "alt": "Logo"}],
                    "forms": [{"action": "/search", "controls_missing_labels": 0}],
                    "social_links": [{"href": "https://www.youtube.com/exampledept", "text": "YouTube"}],
                    "language_links": [{"href": "/hi", "text": "हिन्दी", "hreflang": "hi"}],
                    "policy_links": [{"href": "/privacy-policy", "text": "Privacy Policy"}],
                },
            }
        ],
    }


def _findings() -> list[dict]:
    return [
        {
            "clause_id": "Q05",
            "status": "pass",
            "evidence": "Last updated information found.",
            "confidence": 0.9,
            "method": "rule",
            "automation_level": "automated",
            "evidence_locations": [
                {
                    "page_url": "https://example.gov.in/",
                    "signal": "has_last_updated",
                }
            ],
        }
    ]


def _site_signals() -> dict:
    return {
        "crawled_page_count": 3,
        "page_type_counts": {"homepage": 1, "contact": 1, "content": 1},
        "pages_by_type": {"homepage": ["https://example.gov.in/"]},
        "unique_content_fingerprint_count": 2,
        "unique_template_fingerprint_count": 1,
        "site_total_document_links": 1,
        "site_total_social_links": 1,
        "site_total_language_links": 1,
        "site_total_policy_links": 1,
        "site_has_header": True,
        "site_has_footer": True,
        "site_has_nav": True,
        "site_has_main_landmark": True,
        "site_has_contact_link": True,
        "site_has_about_link": True,
        "site_has_feedback_link": False,
        "site_has_help_link": True,
        "site_has_sitemap_link": True,
        "site_has_search": True,
        "site_hindi_content_present": True,
        "duplicate_content_groups": [
            {"content_fingerprint": "abc", "urls": ["https://example.gov.in/a", "https://example.gov.in/b"], "count": 2}
        ],
        "template_groups": [
            {"template_fingerprint": "def", "urls": ["https://example.gov.in/a", "https://example.gov.in/b"], "count": 2}
        ],
    }


def _document_plan() -> dict:
    return {
        "schema_version": "1.0",
        "status": "inventory_only",
        "documents": [
            {
                "document_id": "doc_123",
                "url": "https://example.gov.in/docs/report.pdf",
                "source_page_url": "https://example.gov.in/",
                "extension": "pdf",
                "document_type": "pdf",
                "link_text": "Annual Report",
                "planned_method": "pdf_text_metadata_extraction",
                "status": "inventory_only",
                "content_extracted": False,
                "requires_fetch": True,
                "evidence_note": "Document was discovered but not parsed.",
            }
        ],
    }


def _document_fetch() -> dict:
    return {
        "schema_version": "1.0",
        "status": "completed",
        "documents": [
            {
                "document_id": "doc_123",
                "url": "https://example.gov.in/docs/report.pdf",
                "source_page_url": "https://example.gov.in/",
                "status": "fetched",
                "local_path": "data/audit_artifacts/ar_test/documents/doc_123.pdf",
                "bytes": 1024,
                "sha256": "abc123",
                "content_extracted": True,
                "text_sample": "Annual report establishes department services and citizen delivery timelines.",
                "extraction_method": "pypdf",
                "extraction_status": "extracted",
                "text_artifact_path": "data/audit_artifacts/ar_test/documents/doc_123.pdf.text.txt",
                "extracted_text_length": 72,
            }
        ],
    }


def test_evidence_graph_normalizes_page_and_signal_evidence() -> None:
    graph = build_evidence_graph(
        _crawl(),
        _findings(),
        document_evidence_plan=_document_plan(),
        document_fetch=_document_fetch(),
        site_signals=_site_signals(),
        artifact_manifest={
            "text_snapshots": [
                {
                    "page_url": "https://example.gov.in/",
                    "path": "data/audit_artifacts/ar_test/text/001_home.txt",
                    "sha256": "text123",
                    "characters": 1200,
                }
            ]
        },
        audit_url="https://example.gov.in/",
    )

    assert graph["schema_version"] == "1.0"
    assert graph["summary"]["page_count"] == 1
    assert graph["summary"]["completed_page_count"] == 1
    assert graph["summary"]["mapped_clause_count"] == 1
    assert graph["summary"]["source_layer_counts"]["static_html"] > 0
    assert graph["summary"]["evidence_type_counts"]["crawl_session"] >= 8
    assert graph["summary"]["evidence_type_counts"]["page_classification"] == 1
    assert graph["summary"]["evidence_type_counts"]["page_fingerprint"] == 1
    assert graph["summary"]["evidence_type_counts"]["document_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["document_evidence_plan"] == 1
    assert graph["summary"]["evidence_type_counts"]["document_artifact"] == 1
    assert graph["summary"]["evidence_type_counts"]["document_text_sample"] == 1
    assert graph["summary"]["evidence_type_counts"]["social_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["language_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["policy_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["site_signal"] >= 10
    assert graph["summary"]["evidence_type_counts"]["duplicate_content_group"] == 1
    assert graph["summary"]["evidence_type_counts"]["template_group"] == 1
    assert graph["summary"]["source_layer_counts"]["crawler_site_aggregate"] >= 10
    assert graph["summary"]["source_layer_counts"]["document_inventory"] == 1
    assert graph["summary"]["evidence_type_counts"]["skipped_url"] == 1
    assert graph["summary"]["evidence_type_counts"]["crawl_frontier_remaining"] == 1
    assert graph["summary"]["skipped_reason_counts"]["Query variant limit reached for this path."] == 1
    assert graph["summary"]["source_layer_counts"]["document_fetcher"] == 1
    assert graph["summary"]["source_layer_counts"]["document_extractor"] == 1
    assert graph["summary"]["source_layer_counts"]["artifact_store"] == 1
    assert graph["summary"]["evidence_type_counts"]["page_text_artifact"] == 1
    assert graph["summary"]["evidence_type_counts"]["html_signal"] > 0
    assert any(
        item["key"] == "signals.visible_text_sample"
        for item in graph["evidence_items"]
    )

    q05_link = graph["clause_evidence_links"][0]
    assert q05_link["clause_id"] == "Q05"
    assert len(q05_link["evidence_ids"]) >= 2

    linked_items = [
        item
        for item in graph["evidence_items"]
        if item["evidence_id"] in q05_link["evidence_ids"]
    ]
    assert any(item["key"] == "signals.has_last_updated" for item in linked_items)
    assert any(item["evidence_type"] == "finding_evidence" for item in linked_items)

    crawl_session_items = [
        item for item in graph["evidence_items"] if item["evidence_type"] == "crawl_session"
    ]
    assert any(item["key"] == "crawl.stop_reason" and item["value"] == "max_pages_reached" for item in crawl_session_items)
    assert any(item["key"] == "crawl.frontier_url_count" and item["value"] == 1 for item in crawl_session_items)


def test_evidence_graph_records_rendered_evidence_when_available() -> None:
    graph = build_evidence_graph(
        _crawl(),
        _findings(),
        rendered_evidence={
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "title": "Rendered Example",
            "viewport": {"width": 1366, "height": 768},
            "screenshot_path": "outputs/example.png",
            "dom_summary": {"focusable_count": 2, "heading_count": 1},
            "focusable_elements": [{"tag": "a", "text": "Contact", "visible": True}],
            "headings": [{"level": 1, "text": "Example"}],
            "landmarks": [{"tag": "main", "role": "main"}],
            "forms": [{"action": "/search", "unlabeled_control_count": 0}],
            "media_elements": [
                {
                    "tag": "video",
                    "src": "https://example.gov.in/intro.mp4",
                    "tracks": [{"kind": "captions", "src": "https://example.gov.in/intro.vtt"}],
                }
            ],
            "regional_text_evidence": [
                {
                    "scripts": ["Devanagari"],
                    "text": "भारत सरकार",
                    "computed_font_family": "Noto Sans Devanagari",
                    "declared_font_ready": True,
                    "clipped": False,
                }
            ],
            "rendered_signals": {
                "table_count": 1,
                "iframe_count": 1,
                "svg_count": 1,
                "tables": [{"caption": "Service delivery", "header_cell_count": 2}],
                "iframes": [{"src": "/map", "title": "Office map", "has_accessible_name": True}],
                "svg_images": [{"title": "Department logo", "description": "Department identity"}],
                "skip_navigation_links": [{"href": "#main", "text": "Skip to main", "target_exists": True}],
                "generic_links": [{"href": "/notice", "text": "Read more"}],
                "new_tab_links_without_warning": [{"href": "/report", "text": "Report"}],
                "file_links": [{"href": "/report.pdf", "text": "Report PDF", "extension": "pdf"}],
            },
            "interaction_trace": {
                "status": "completed",
                "safe_actions": ["keyboard_tab_traversal"],
                "tab_sequence": [{"step": 1, "tag": "a", "text": "Contact"}],
            },
            "responsive_snapshots": [
                {
                    "name": "mobile",
                    "viewport": {"width": 390, "height": 844},
                    "screenshot_path": "outputs/example-mobile.png",
                    "layout": {"horizontal_overflow": False},
                }
            ],
            "browser_scenarios": [
                {
                    "name": "print",
                    "screenshot_path": "outputs/example-print.png",
                    "layout": {"horizontal_overflow": False},
                    "related_gigw_clauses": ["Q20"],
                }
            ],
            "network_events": [
                {
                    "event": "response",
                    "url": "https://example.gov.in/app.js",
                    "method": "GET",
                    "resource_type": "script",
                    "status": 200,
                }
            ],
            "console_messages": [{"type": "warning", "text": "Sample warning"}],
            "accessibility_snapshot": {"role": "WebArea", "name": "Example"},
        },
        accessibility_analysis={
            "status": "fail",
            "engine": "rendered_accessibility_static",
            "checks": [
                {
                    "check_id": "RA05",
                    "title": "Rendered form controls have accessible labels",
                    "status": "fail",
                    "severity": "critical",
                    "evidence": "1 rendered form control lacks accessible labels.",
                    "evidence_key": "render.forms",
                    "confidence": 0.9,
                }
            ],
        },
        browser_evidence={
            "status": "collected",
            "observations": [
                {
                    "observation_id": "BE-KEYBOARD-001",
                    "category": "keyboard_navigation",
                    "page_url": "https://example.gov.in/",
                    "status": "evidence_collected",
                    "summary": "Keyboard traversal recorded 1 step.",
                    "related_gigw_clauses": ["A21", "A29"],
                    "confidence": 0.85,
                    "signals": {"tab_sequence": [{"step": 1, "tag": "a"}]},
                    "limitation": "Bounded traversal only.",
                }
            ],
        },
        external_accessibility_analyses=[
            {
                "engine": "axe-core",
                "status": "fail",
                "page_url": "https://example.gov.in/",
                "rules": [
                    {
                        "rule_id": "image-alt",
                        "engine": "axe-core",
                        "status": "violation",
                        "impact": "critical",
                        "title": "Images must have alternate text",
                        "page_url": "https://example.gov.in/",
                        "related_gigw_clauses": ["A01"],
                        "wcag_success_criteria": ["1.1.1"],
                        "nodes": [{"target": ["img.logo"]}],
                    }
                ],
            }
        ],
    )

    assert graph["summary"]["source_layer_counts"]["browser"] > 2
    assert graph["summary"]["evidence_type_counts"]["screenshot"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_focusable"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_media"] == 1
    assert graph["summary"]["evidence_type_counts"]["responsive_snapshot"] == 1
    assert graph["summary"]["evidence_type_counts"]["browser_scenario"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_network_event"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_table"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_iframe"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_svg"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_skip_navigation_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_generic_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_unannounced_new_tab"] == 1
    assert graph["summary"]["evidence_type_counts"]["rendered_document_link"] == 1
    assert graph["summary"]["evidence_type_counts"]["regional_text_rendering"] == 1
    assert graph["summary"]["evidence_type_counts"]["browser_interaction_trace"] == 1
    assert graph["summary"]["evidence_type_counts"]["accessibility_snapshot"] == 1
    assert graph["summary"]["evidence_type_counts"]["accessibility_check"] == 1
    assert graph["summary"]["source_layer_counts"]["accessibility_engine"] == 1
    assert graph["summary"]["evidence_type_counts"]["external_accessibility_rule"] == 1
    assert graph["summary"]["source_layer_counts"]["external_accessibility_engine"] == 1
    assert graph["summary"]["evidence_type_counts"]["browser_observation"] == 1
    assert graph["summary"]["source_layer_counts"]["browser_clause_evidence"] == 1
    assert all(item.get("collected_at") for item in graph["evidence_items"])
    assert all(item.get("evidence_quality") for item in graph["evidence_items"])


def test_evidence_graph_links_axe_pass_support_to_official_clause_without_finding() -> None:
    graph = build_evidence_graph(
        _crawl(),
        [],
        external_accessibility_analyses=[
            {
                "engine": "axe-core",
                "status": "pass",
                "page_url": "https://example.gov.in/",
                "rules": [
                    {
                        "rule_id": "html-has-lang",
                        "engine": "axe-core",
                        "status": "pass",
                        "impact": "serious",
                        "title": "The html element must have a lang attribute",
                        "page_url": "https://example.gov.in/",
                        "related_gigw_clauses": ["A38"],
                        "wcag_success_criteria": ["3.1.1"],
                        "nodes": [{"target": ["html"]}],
                    }
                ],
            }
        ],
    )

    links = {link["clause_id"]: link for link in graph["clause_evidence_links"]}

    assert links["A38"]["status"] == "supporting_pass_evidence"
    assert links["A38"]["method"] == "accessibility_engine"
    assert links["A38"]["mapping_basis"] == "external_accessibility_wcag_supporting_evidence"
    assert len(links["A38"]["evidence_ids"]) == 1
    assert graph["summary"]["mapped_clause_count"] == 1


def test_evidence_graph_records_soft_404_probe_without_creating_a_finding() -> None:
    graph = build_evidence_graph(
        _crawl(),
        _findings(),
        soft_404_evidence={
            "status": "completed",
            "baseline": {
                "requested_url": "https://example.gov.in/.well-known/gigw-audit-missing-test",
                "final_url": "https://example.gov.in/.well-known/gigw-audit-missing-test",
                "http_status_code": 200,
                "soft_response_suspected": True,
            },
            "pages": [
                {
                    "page_url": "https://example.gov.in/old",
                    "status": "confirmed_template_match",
                    "combined_similarity": 0.98,
                },
                {
                    "page_url": "https://example.gov.in/help",
                    "status": "suspected",
                    "combined_similarity": 0.2,
                },
            ],
        },
    )

    assert graph["summary"]["evidence_type_counts"]["soft_404_baseline"] == 1
    assert graph["summary"]["evidence_type_counts"]["soft_404_page_assessment"] == 2
    assert graph["summary"]["source_layer_counts"]["soft_404_probe"] == 3
    assert len(graph["clause_evidence_links"]) == len(_findings())


def test_evidence_graph_maps_visual_review_findings_to_rendered_evidence() -> None:
    graph = build_evidence_graph(
        _crawl(),
        [
            {
                "clause_id": "Q01",
                "status": "manual",
                "evidence": "Visual review required.",
                "confidence": 0.4,
                "method": "vlm",
                "automation_level": "ai_assisted",
                "evidence_locations": [
                    {
                        "page_url": "https://example.gov.in/",
                        "evidence_type": "visual_review_target",
                        "signal": "rendered_homepage_or_entry_page",
                    }
                ],
            }
        ],
        rendered_evidence={
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "title": "Rendered Example",
            "screenshot_path": "outputs/example.png",
            "dom_summary": {"focusable_count": 2},
        },
    )

    link = graph["clause_evidence_links"][0]
    linked_items = [
        item for item in graph["evidence_items"]
        if item["evidence_id"] in link["evidence_ids"]
    ]

    assert any(item["evidence_type"] == "screenshot" for item in linked_items)
    assert any(item["evidence_type"] == "rendered_page" for item in linked_items)


def test_evidence_graph_records_rendered_text_sample_for_nlp() -> None:
    graph = build_evidence_graph(
        _crawl(),
        _findings(),
        rendered_evidence={
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "text_sample": "Rendered visible text for semantic analysis.",
        },
    )

    rendered_text = [
        item
        for item in graph["evidence_items"]
        if item["evidence_type"] == "rendered_text_sample"
    ]

    assert len(rendered_text) == 1
    assert rendered_text[0]["key"] == "render.text_sample"


def test_evidence_graph_maps_l08_to_page_level_indicator_and_text_context() -> None:
    crawl = _crawl()
    crawl["status"] = "completed"
    crawl["pages"][0]["signals"]["title"] = "Coming Soon"
    crawl["pages"][0]["signals"]["visible_text_sample"] = "This page is coming soon."
    crawl["pages"][0]["signals"]["under_construction_indicators"] = ["coming soon"]
    graph = build_evidence_graph(
        crawl,
        [
            {
                "clause_id": "L08",
                "status": "fail",
                "evidence": "Under-construction evidence found.",
                "confidence": 0.8,
                "method": "nlp",
                "automation_level": "ai_assisted",
                "evidence_locations": [
                    {
                        "page_url": "https://example.gov.in/",
                        "evidence_type": "page_signal",
                        "signal": "under_construction_indicators",
                    }
                ],
            }
        ],
        site_signals={
            **_site_signals(),
            "site_under_construction_indicators": [
                {
                    "page_url": "https://example.gov.in/",
                    "indicators": ["coming soon"],
                }
            ],
        },
        audit_url="https://example.gov.in/",
    )
    link = next(link for link in graph["clause_evidence_links"] if link["clause_id"] == "L08")
    linked_items = [
        item for item in graph["evidence_items"] if item["evidence_id"] in link["evidence_ids"]
    ]

    assert any(item["key"] == "signals.under_construction_indicators" for item in linked_items)
    assert any(item["key"] == "signals.visible_text_sample" for item in linked_items)
    assert any(item["key"] == "site.site_under_construction_indicators" for item in linked_items)


def test_evidence_graph_maps_l10_to_explicit_multilingual_pairs() -> None:
    graph = build_evidence_graph(
        _crawl(),
        [
            {
                "clause_id": "L10",
                "status": "partial",
                "evidence": "Hindi-English parity remains pending.",
                "confidence": 0.6,
                "method": "nlp",
                "automation_level": "ai_assisted",
                "evidence_locations": [],
            }
        ],
        multilingual_pair_manifest={
            "status": "collected",
            "pairs": [
                {
                    "pair_id": "MLP-example",
                    "source_url": "https://example.gov.in/",
                    "target_url": "https://example.gov.in/hi",
                    "status": "completed_pair",
                    "relation_confidence": 0.97,
                }
            ],
        },
    )
    link = next(link for link in graph["clause_evidence_links"] if link["clause_id"] == "L10")
    linked_items = [
        item for item in graph["evidence_items"] if item["evidence_id"] in link["evidence_ids"]
    ]

    assert graph["summary"]["evidence_type_counts"]["multilingual_page_pair"] == 1
    assert any(item["evidence_type"] == "multilingual_page_pair" for item in linked_items)


def test_evidence_graph_records_passive_tls_metadata() -> None:
    graph = build_evidence_graph(
        _crawl(),
        _findings(),
        security_evidence={
            "schema_version": "1.0",
            "tls": {
                "status": "completed",
                "url": "https://example.gov.in/",
                "hostname": "example.gov.in",
                "port": 443,
                "tls_version": "TLSv1.3",
                "cipher": {"name": "TLS_AES_256_GCM_SHA384"},
                "certificate": {"sha256": "abc123"},
            },
        },
    )

    assert graph["summary"]["evidence_type_counts"]["tls_metadata"] == 4
    assert graph["summary"]["source_layer_counts"]["security_passive"] == 4


def test_evidence_graph_records_passive_security_headers() -> None:
    graph = build_evidence_graph(
        _crawl(),
        _findings(),
        security_evidence={
            "schema_version": "1.0",
            "headers": {
                "status": "completed",
                "checked_page_count": 1,
                "pages": [
                    {
                        "page_url": "https://example.gov.in/",
                        "present": {"strict-transport-security": "max-age=31536000"},
                        "missing": ["content-security-policy"],
                    }
                ],
            },
        },
    )

    assert graph["summary"]["evidence_type_counts"]["security_header"] == 1
    assert graph["summary"]["evidence_type_counts"]["security_header_missing"] == 1
    assert graph["summary"]["source_layer_counts"]["security_passive"] == 2
