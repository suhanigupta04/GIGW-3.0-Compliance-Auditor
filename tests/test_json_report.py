from app.reports.json_report import build_compact_json_report, build_json_report
from app.scanners.gigw_scanner import run_full_audit


def _audit_result() -> dict:
    page = {
        "status": "completed",
        "final_url": "https://example.com",
        "audit_mode": "official_pre_audit",
        "domain_policy_status": "fail",
        "is_https": True,
        "is_gov_in_domain": False,
        "has_last_updated": True,
        "has_about_link": True,
        "has_contact_link": True,
        "has_feedback_link": True,
        "has_india_gov_reference": True,
        "has_help_link": True,
        "title": "Sample Department Portal",
        "language": "en",
        "meta_description": "Sample government portal.",
        "meta_keywords": "sample, government",
        "has_search": True,
        "has_sitemap_link": True,
        "image_count": 1,
        "images_missing_alt": 0,
        "images_empty_alt": 0,
        "has_skip_navigation": True,
        "all_links": [],
        "hindi_content_present": True,
    }
    result = run_full_audit(page)
    result["audit_mode"] = "official_pre_audit"
    result["audit_profile"] = {
        "profile_id": "complete",
        "label": "Complete GIGW audit",
    }
    result["clause_catalog"] = {
        "guideline_version": "GIGW 3.0",
        "schema_version": "1.0",
    }
    result["crawl"] = {
        "status": "partial",
        "stop_reason": "max_pages_reached",
        "config": {"max_pages": 25, "max_depth": 2},
        "pages": [
            {
                "final_url": "https://example.com",
                "status": "completed",
                "signals": {"crawl_discovery_omitted_link_count": 3},
            }
        ],
        "skipped_urls": [
            {
                "url": "https://example.com/calendar?month=2",
                "reason": "Query variant limit reached for this path.",
                "source": "link",
                "depth": 1,
                "reason_code": "query_variant_limit",
            }
        ],
        "discovered_url_count": 26,
        "frontier_url_count": 1,
        "frontier_urls": [
            {
                "url": "https://example.com/contact",
                "depth": 1,
                "source": "link",
                "parent_url": "https://example.com",
            }
        ],
        "limits_reached": ["max_pages"],
        "crawl_duration_seconds": 1.25,
        "page_status_counts": {"completed": 1},
    }
    result["site_signals"] = {
        "document_inventory": [
            {
                "document_id": "doc_123",
                "url": "https://example.com/reports/annual-report.pdf",
                "source_page_url": "https://example.com",
                "extension": "pdf",
                "document_type": "pdf",
                "link_text": "Annual Report",
            }
        ]
    }
    result["document_fetch"] = {
        "schema_version": "1.0",
        "status": "completed",
        "documents": [
            {
                "document_id": "doc_123",
                "url": "https://example.com/reports/annual-report.pdf",
                "source_page_url": "https://example.com",
                "status": "fetched",
                "local_path": "data/audit_artifacts/ar_test/documents/doc_123.pdf",
                "bytes": 1024,
                "sha256": "abc123",
                "content_extracted": True,
                "text_sample": "Annual report text sample.",
                "extraction_status": "extracted",
                "extraction_method": "pypdf",
                "text_artifact_path": "data/audit_artifacts/ar_test/documents/doc_123.pdf.text.txt",
            }
        ],
        "summary": {
            "attempted_count": 1,
            "fetched_count": 1,
            "content_extracted_count": 1,
            "extracted_text_artifact_count": 1,
            "extraction_status_counts": {"extracted": 1},
            "failed_count": 0,
            "document_fetch_note": "Document files are safely downloaded and hashed as audit artifacts.",
        },
    }
    result["ocr_readiness"] = {
        "ready_for_ocr": False,
        "python_adapter_available": False,
        "native_runtime_available": False,
        "adapter_module": "pytesseract",
        "native_binary": "tesseract",
        "native_version": None,
        "errors": ["pytesseract is not installed.", "tesseract executable was not found."],
        "warnings": [],
    }
    result["security_evidence"] = {
        "schema_version": "1.0",
        "tls": {
            "status": "completed",
            "url": "https://example.com",
            "hostname": "example.com",
            "port": 443,
            "tls_version": "TLSv1.3",
            "cipher": {"name": "TLS_AES_256_GCM_SHA384"},
            "certificate": {"sha256": "abc123"},
        },
        "headers": {
            "status": "completed",
            "checked_page_count": 1,
            "present_counts": {
                "strict-transport-security": 1,
                "content-security-policy": 0,
            },
            "missing_counts": {
                "strict-transport-security": 0,
                "content-security-policy": 1,
            },
            "summary": {
                "all_pages_hsts": True,
                "all_pages_csp": False,
            },
            "pages": [
                {
                    "page_url": "https://example.com",
                    "present": {"strict-transport-security": "max-age=31536000"},
                    "missing": ["content-security-policy"],
                }
            ],
        },
        "summary": {
            "tls_status": "completed",
            "tls_version": "TLSv1.3",
            "certificate_sha256": "abc123",
            "security_headers_status": "completed",
            "security_note": "Passive TLS evidence is collected without invasive scanning.",
        },
    }
    result["soft_404_evidence"] = {
        "schema_version": "1.0",
        "status": "completed",
        "baseline": {
            "requested_url": "https://example.com/.well-known/gigw-audit-missing-test",
            "http_status_code": 200,
            "soft_response_suspected": True,
        },
        "pages": [
            {"page_url": "https://example.com/old", "status": "confirmed_template_match"},
            {"page_url": "https://example.com/help", "status": "suspected"},
        ],
        "summary": {
            "confirmed_count": 1,
            "suspected_count": 1,
            "baseline_returned_success_status": True,
            "note": "Phrase-only detections remain suspected and are not compliance failures.",
        },
    }
    result["rendered_evidence"] = {
        "status": "completed",
        "language": "en",
        "final_url": "https://example.com",
        "title": "Rendered Example",
        "viewport": {"width": 1366, "height": 768},
        "links": [{"href": "https://example.com/contact"}],
        "images": [{"src": "https://example.com/logo.png", "alt": "Logo"}],
        "forms": [{"action": "https://example.com/search", "unlabeled_control_count": 0}],
        "buttons": [{"text": "Search", "aria_label": None}],
        "focusable_elements": [{"tag": "a", "text": "Contact", "visible": True}],
        "headings": [{"level": 1, "text": "Rendered Example"}],
        "landmarks": [{"tag": "main", "role": "main"}],
        "dom_summary": {"focusable_count": 1, "heading_count": 1, "document_language": "en"},
        "accessibility_snapshot": {"role": "WebArea", "name": "Rendered Example"},
        "console_messages": [{"type": "warning", "text": "Sample warning"}],
        "page_errors": [],
        "screenshot_path": None,
    }
    result["rendered_pages"] = [
        result["rendered_evidence"],
        {
            **result["rendered_evidence"],
            "requested_url": "https://example.com/contact",
            "final_url": "https://example.com/contact",
            "title": "Rendered Contact",
            "screenshot_path": "outputs/contact.png",
        },
    ]
    result["external_accessibility_analyses"] = [
        {
            "schema_version": "1.0",
            "engine": "axe-core",
            "status": "fail",
            "page_url": "https://example.com",
            "rules": [
                {
                    "rule_id": "image-alt",
                    "engine": "axe-core",
                    "status": "violation",
                    "impact": "critical",
                    "title": "Images must have alternate text",
                    "description": "Images require text alternatives.",
                    "help_url": "https://dequeuniversity.com/rules/axe/image-alt",
                    "page_url": "https://example.com",
                    "wcag_success_criteria": ["1.1.1"],
                    "related_gigw_clauses": ["A01"],
                    "nodes": [{"target": ["img.logo"]}],
                    "tags": ["wcag111"],
                    "raw": {"id": "image-alt"},
                }
            ],
            "summary": {
                "rule_count": 1,
                "violation_count": 1,
                "incomplete_count": 0,
                "pass_count": 0,
                "related_clause_count": 1,
                "related_clause_ids": ["A01"],
                "engine_note": "External accessibility engine results are normalized as evidence.",
            },
        }
    ]
    result["multilingual_pair_manifest"] = {
        "schema_version": "1.0",
        "status": "collected",
        "pairs": [
            {
                "pair_id": "MLP-example",
                "source_url": "https://example.com",
                "target_url": "https://example.com/hi",
                "source_language": "en",
                "target_language": "hi",
                "status": "target_not_acquired",
                "relation_basis": "hreflang",
                "relation_confidence": 0.97,
                "reciprocal": False,
            }
        ],
        "summary": {
            "pair_count": 1,
            "completed_pair_count": 0,
            "unresolved_pair_count": 1,
            "reciprocal_pair_count": 0,
            "target_language_counts": {"hi": 1},
            "status_counts": {"target_not_acquired": 1},
            "evidence_note": "Explicit relation only.",
        },
    }
    return result


def test_json_report_contains_audit_metadata_and_summary() -> None:
    report = build_json_report(_audit_result())

    assert report["schema_version"] == "1.0"
    assert report["audit"]["audit_mode"] == "official_pre_audit"
    assert report["audit"]["audit_profile"]["profile_id"] == "complete"
    assert report["audit"]["clause_catalog"]["guideline_version"] == "GIGW 3.0"
    assert report["crawl"]["config"]["max_pages"] == 25
    assert report["crawl"]["pages"][0]["final_url"] == "https://example.com"
    assert report["rendered_evidence"]["status"] == "completed"
    assert report["summary"]["crawl"]["status"] == "partial"
    assert report["summary"]["crawl"]["stop_reason"] == "max_pages_reached"
    assert report["summary"]["crawl"]["completed_pages"] == 1
    assert report["summary"]["crawl"]["max_pages"] == 25
    assert report["summary"]["crawl"]["frontier_url_count"] == 1
    assert report["summary"]["crawl"]["frontier_urls"][0]["url"] == "https://example.com/contact"
    assert report["summary"]["crawl"]["skipped_urls"] == 1
    assert report["summary"]["crawl"]["skipped_reason_counts"]["Query variant limit reached for this path."] == 1
    assert report["summary"]["crawl"]["skipped_reason_code_counts"]["query_variant_limit"] == 1
    assert report["summary"]["crawl"]["crawl_discovery_omitted_link_count"] == 3
    assert report["summary"]["crawl"]["limits_reached"] == ["max_pages"]
    assert report["summary"]["crawl"]["scope_classification"] == "bounded_sample"
    assert "crawl frontier" in report["summary"]["crawl"]["frontier_note"]
    assert report["summary"]["crawl"]["page_status_counts"]["completed"] == 1
    assert report["summary"]["crawl"]["browser_profile_pages"] == 0
    assert report["summary"]["rendered_evidence"]["status"] == "completed"
    assert report["summary"]["rendered_evidence"]["link_count"] == 1
    assert report["summary"]["rendered_evidence"]["focusable_count"] == 1
    assert report["summary"]["rendered_evidence"]["accessibility_snapshot_available"] is True
    assert report["summary"]["rendered_evidence"]["console_message_count"] == 1
    assert report["summary"]["rendered_pages"]["page_count"] == 2
    assert report["summary"]["rendered_pages"]["render_attempt_count"] == 2
    assert report["summary"]["rendered_pages"]["unique_completed_page_count"] == 2
    assert report["summary"]["rendered_pages"]["screenshot_count"] == 1
    assert report["summary"]["rendered_pages"]["focusable_count"] == 2
    assert report["summary"]["rendered_pages"]["dom_focusable_count"] == 2
    assert report["summary"]["rendered_pages"]["status_counts"]["completed"] == 2
    assert report["summary"]["rendered_pages"]["render_failure_count"] == 0
    assert "not pytest failures" in report["summary"]["rendered_pages"]["rendered_page_note"]
    assert report["summary"]["accessibility_analysis"]["check_count"] == 8
    assert report["summary"]["accessibility_analysis"]["status"] == "pass"
    assert report["summary"]["external_accessibility"]["status"] == "fail"
    assert report["summary"]["external_accessibility"]["violation_count"] == 1
    assert report["summary"]["external_accessibility"]["violation_node_count"] == 1
    assert report["summary"]["external_accessibility"]["related_clause_ids"] == ["A01"]
    assert report["browser_evidence"]["status"] == "collected"
    assert report["summary"]["browser_evidence"]["observation_count"] == 24
    assert report["summary"]["browser_evidence"]["related_clause_count"] > 0
    assert report["summary"]["multilingual_pairs"]["pair_count"] == 1
    assert report["summary"]["multilingual_pairs"]["unresolved_pair_count"] == 1
    assert report["audit_validation"]["valid"] is True
    assert report["summary"]["audit_validation"]["finding_count"] == 25
    assert report["document_evidence_plan"]["status"] == "inventory_only"
    assert report["document_fetch"]["summary"]["fetched_count"] == 1
    assert report["summary"]["documents"]["document_count"] == 1
    assert report["summary"]["documents"]["fetched_count"] == 1
    assert report["summary"]["documents"]["content_extracted_count"] == 1
    assert report["summary"]["documents"]["extracted_text_artifact_count"] == 1
    assert report["summary"]["documents"]["extraction_status_counts"] == {"extracted": 1}
    assert report["ocr_readiness"]["ready_for_ocr"] is False
    assert report["summary"]["documents"]["ocr_readiness"]["status"] == "blocked"

    assert report["summary"]["documents"]["ocr_readiness"]["python_adapter_available"] is False
    assert "scanned document checks" in report["summary"]["documents"]["ocr_readiness"]["readiness_note"]
    assert report["summary"]["security"]["tls_status"] == "completed"
    assert report["summary"]["security"]["tls_version"] == "TLSv1.3"
    assert report["summary"]["security"]["certificate_sha256"] == "abc123"
    assert report["summary"]["security"]["security_headers_status"] == "completed"
    assert report["summary"]["security"]["security_header_checked_page_count"] == 1
    assert report["summary"]["security"]["all_pages_hsts"] is True
    assert report["summary"]["security"]["all_pages_csp"] is False
    assert report["summary"]["soft_404"]["confirmed_count"] == 1
    assert report["summary"]["soft_404"]["suspected_count"] == 1
    assert report["soft_404_evidence"]["status"] == "completed"
    assert report["summary"]["documents"]["planned_method_counts"]["pdf_text_metadata_extraction"] == 1
    assert report["summary"]["evidence_graph"]["evidence_item_count"] > 0
    assert report["summary"]["evidence_graph"]["clause_link_count"] == 25
    assert "Future AI agents" in report["summary"]["evidence_graph"]["evidence_note"]
    assert report["evidence_completeness"]["valid"] is True
    assert report["summary"]["evidence_completeness"]["clause_count"] == 88
    assert report["summary"]["evidence_completeness"]["average_runtime_evidence_completeness"] > 0
    assert "visual_model_output" in report["summary"]["evidence_completeness"]["missing_channels"]
    assert report["summary"]["evidence_readiness"]["clause_count"] == 88
    assert report["summary"]["evidence_readiness"]["partial_count"] > 0
    assert report["summary"]["evidence_readiness"]["missing_count"] >= 0
    assert report["summary"]["evidence_readiness"]["top_incomplete_clauses"]
    assert "Judgement eligibility" in report["summary"]["evidence_readiness"]["readiness_note"]
    assert report["summary"]["evidence_readiness"]["not_judgeable_count"] > 0
    assert report["evidence_completeness"]["clauses"][0]["domain"]
    assert report["evidence_completeness"]["clauses"][0]["title"]
    assert report["execution_plan"]["clause_count"] == 88
    assert report["execution_plan_validation"]["valid"] is True
    assert sum(report["summary"]["execution_plan"]["disposition_counts"].values()) == 88
    assert report["summary"]["execution_plan_validation"]["valid"] is True
    assert report["ai_task_plan"]["task_count"] > 0
    assert report["summary"]["ai_task_plan"]["task_count"] == report["ai_task_plan"]["task_count"]
    assert report["summary"]["ai_task_plan"]["blocked_task_count"] >= 0
    assert "AI tasks are evidence packets" in report["summary"]["ai_task_plan"]["task_policy"]
    assert "judgement_layer_counts" in report["summary"]["ai_task_plan"]
    assert "retrieval_grounded_task_count" in report["summary"]["ai_task_plan"]
    assert report["ai_task_readiness"]["task_count"] == report["ai_task_plan"]["task_count"]
    assert report["summary"]["ai_task_readiness"]["task_count"] == report["ai_task_plan"]["task_count"]
    assert "readiness_state_counts" in report["summary"]["ai_task_readiness"]
    assert report["ai_execution"]["adapter_id"] == "abstain/no_model_configured"
    assert report["summary"]["ai_execution"]["accepted_finding_count"] == 0
    assert report["summary"]["ai_execution"]["skipped_task_count"] >= 0
    assert "fail-closed" in report["summary"]["ai_execution"]["execution_note"]
    assert report["ai_execution"]["execution_manifest"]["task_count"] == report["ai_execution"]["input_task_count"]
    assert report["summary"]["ai_execution"]["task_outcome_counts"]
    assert report["summary"]["ai_execution"]["judgement_layer_counts"]
    assert report["ai_scoring_gate"]["scoring_accepted_ai_finding_count"] == 0
    assert report["summary"]["ai_scoring_gate"]["blocked_ai_finding_count"] == 0
    assert report["ai_scoring_gate_validation"]["valid"] is True
    assert report["summary"]["ai_scoring_gate_validation"]["valid"] is True
    assert report["ai_review_observations"]["summary"]["observation_count"] >= 0
    assert "review_note" in report["summary"]["ai_review_observations"]
    assert "ai_finding_merge" in report
    assert report["ai_layer_readiness"]["ready_for_scoring"] is True
    assert report["summary"]["ai_layer_readiness"]["scoring_ready_layer_count"] == 6
    assert report["summary"]["ai_layer_readiness"]["blocked_layer_ids"] == []
    assert "reviewed benchmark corpus" in report["summary"]["ai_layer_readiness"][
        "readiness_note"
    ]
    assert report["engine_decision_validation"]["finding_count"] == 25
    assert report["summary"]["engine_decision_validation"]["finding_count"] == 25
    assert report["summary"]["clause_execution"]["final_finding_count"] == 25
    assert report["summary"]["clause_execution"]["executed_layer_count"] == 0
    assert report["clause_executor_registry"]["valid"] is True
    assert report["summary"]["clause_executor_registry"]["catalog_clause_count"] == 88
    assert report["summary"]["clause_executor_registry"]["executable_clause_count"] < 88
    assert report["official_88_clause_audit"]["official_clause_count"] == 88
    assert report["official_88_clause_audit"]["scored_pass_fail_clause_count"] > 0
    assert report["official_88_clause_audit"]["not_judged_clause_count"] > 0
    assert report["official_88_clause_audit"]["full_score_available"] is True
    assert report["official_88_clause_audit"]["complete_public_score"] is not None
    assert report["official_88_clause_audit"]["assessment_coverage_percent"] == 100.0
    assert (
        report["official_88_clause_audit"]["assessment_pass_count"]
        + report["official_88_clause_audit"]["assessment_fail_count"]
        + report["official_88_clause_audit"]["assessment_not_applicable_count"]
        + report["official_88_clause_audit"]["assessment_manual_required_count"]
        + report["official_88_clause_audit"]["assessment_not_tested_count"]
    ) == 88
    assert len(report["official_88_clause_audit"]["clause_rows"]) == 88
    assert report["summary"]["official_88_clause_audit"]["official_clause_count"] == 88
    assert "clause_rows" not in report["summary"]["official_88_clause_audit"]
    assert report["engine_coverage_matrix"]["clause_count"] == 88
    assert report["summary"]["engine_coverage_matrix"]["executor_mapped_clause_count"] > 0
    assert report["official_clause_mapping"]["official_clause_count"] == 88
    assert report["official_clause_mapping"]["mapped_clause_count"] == 88
    assert report["official_clause_mapping"]["valid"] is True
    assert report["summary"]["official_clause_mapping"]["mapped_all_official_clauses"] is True
    assert len(report["official_clause_mapping"]["rows"]) == 88
    assert report["evidence_graph"]["clause_evidence_links"]
    assert report["summary"]["confidence"]["cumulative_confidence_score"] > 0
    assert "separate from the compliance score" in report["summary"]["confidence"]["confidence_note"]
    assert report["findings"][0]["clause_grounding"]["clause_id"]
    assert report["findings"][0]["clause_grounding"]["statement"]
    assert report["findings"][0]["evidence_locations"]
    assert report["summary"]["total_findings"] == 25
    assert report["summary"]["coverage"]["catalog_clause_count"] == 88
    assert report["summary"]["coverage"]["current_finding_count"] == 25
    assert report["summary"]["coverage"]["active_catalog_clause_count"] < 88
    assert report["summary"]["coverage"]["scored_finding_count"] > 0
    assert report["summary"]["coverage"]["catalog_judgement_coverage_percent"] < 100
    assert report["summary"]["coverage"]["implementation_counts"].get("planned", 0) == 0
    assert report["summary"]["coverage"]["implementation_counts"]["backend_required"] > 0
    assert report["summary"]["by_domain"]["quality"] > 0
    assert report["summary"]["by_observed_risk"]["manual_review_pending"] > 0
    assert "official clause importance" in report["summary"]["severity_note"]


def test_json_report_surfaces_http_crawl_recovery_details() -> None:
    audit_result = _audit_result()
    audit_result["crawl"] = {
        "status": "partial",
        "stop_reason": "rendered_seed_fallback_after_http_failure",
        "config": {
            "max_pages": 100,
            "max_depth": 3,
            "rendered_seed_fallback": True,
            "crawl_recovery": {
                "enabled": True,
                "original_completed_page_count": 0,
                "original_error_samples": ["The hostname could not be resolved by DNS."],
                "recovered_url": "https://example.com/",
            },
        },
        "pages": [
            {
                "requested_url": "https://example.com/",
                "final_url": "https://example.com/",
                "status": "completed",
                "request_profile": "playwright.chromium",
                "signals": {},
            }
        ],
        "errors": [
            "The hostname could not be resolved by DNS.",
            "HTTP crawler collected zero HTML pages; seed page was recovered from rendered browser DOM.",
        ],
        "limits_reached": ["http_crawl_unavailable"],
        "frontier_url_count": 0,
        "discovered_url_count": 1,
        "page_status_counts": {"completed": 1},
    }

    report = build_json_report(audit_result)
    crawl_summary = report["summary"]["crawl"]

    assert crawl_summary["http_crawl_unavailable"] is True
    assert crawl_summary["error_samples"][0] == "The hostname could not be resolved by DNS."
    assert crawl_summary["crawl_recovery"]["original_completed_page_count"] == 0
    assert "Primary HTTP crawl failed" in crawl_summary["completeness_note"]


def test_json_report_displays_only_engine_accepted_findings() -> None:
    audit_result = _audit_result()
    candidate_findings = list(audit_result["findings"])
    rejected_candidate = candidate_findings[0]
    accepted_findings = candidate_findings[1:]
    audit_result["engine_assessment"] = {
        "schema_version": "1.0",
        "valid": False,
        "accepted_findings": accepted_findings,
        "rejected_findings": [
            {
                "finding_index": 0,
                "clause_id": rejected_candidate["clause_id"],
                "status": rejected_candidate["status"],
                "reasons": ["test_rejection"],
                "finding": rejected_candidate,
            }
        ],
        "clause_outcomes": [],
        "summary": {
            "input_finding_count": len(candidate_findings),
            "accepted_finding_count": len(accepted_findings),
            "rejected_finding_count": 1,
            "engine_note": "test gate",
        },
    }

    report = build_json_report(audit_result)

    assert len(report["candidate_findings"]) == len(candidate_findings)
    assert len(report["findings"]) == len(accepted_findings)
    assert report["summary"]["candidate_finding_count"] == len(candidate_findings)
    assert report["summary"]["accepted_finding_count"] == len(accepted_findings)
    assert report["summary"]["rejected_finding_count"] == 1
    assert rejected_candidate["clause_id"] in {
        finding["clause_id"] for finding in report["candidate_findings"]
    }
    assert rejected_candidate not in report["findings"]


def test_json_report_uses_attached_ai_benchmark_readiness() -> None:
    audit_result = _audit_result()
    audit_result["benchmark_ai_layer_readiness"] = {
        "layers": {
            "rag_mapping": {"ready_for_scoring": False, "violations": ["rag blocked"]},
            "nlp_judgement": {"ready_for_scoring": True, "violations": []},
            "vlm_judgement": {"ready_for_scoring": False, "violations": ["vlm blocked"]},
            "browser_judgement": {"ready_for_scoring": False, "violations": ["browser blocked"]},
            "accessibility_mapping": {"ready_for_scoring": False, "violations": ["accessibility blocked"]},
            "document_judgement": {"ready_for_scoring": False, "violations": ["document blocked"]},
        }
    }

    report = build_json_report(audit_result)

    assert report["ai_layer_readiness"]["benchmark_readiness_attached"] is True
    assert report["ai_layer_readiness"]["layers"]["nlp_judgement"]["ready_for_scoring"] is True
    assert report["ai_layer_readiness"]["layers"]["nlp_judgement"]["runtime_status"] == "benchmark_ready"
    assert report["summary"]["ai_layer_readiness"]["scoring_ready_layer_count"] == 1
    assert "ai_scoring_gate" in report
    assert report["summary"]["ai_layer_readiness"]["blocked_layer_ids"] == [
        "rag_mapping",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    ]


def test_compact_report_preserves_separate_ai_task_and_execution_state() -> None:
    report = build_json_report(_audit_result())
    compact = build_compact_json_report(report)

    assert compact["ai_task_plan"]["task_count"] == report["ai_task_plan"]["task_count"]
    assert compact["ai_task_plan"]["ready_task_count"] == report["ai_task_plan"]["ready_task_count"]
    assert compact["ai_task_plan"]["compact"] is True
    assert compact["ai_task_plan"]["tasks"]

    first_task = compact["ai_task_plan"]["tasks"][0]
    assert first_task["clause_id"]
    assert first_task["primary_method"]
    assert "processing_layers" in first_task
    assert "judgement_rubric" in first_task
    assert "judgement_layer" in first_task
    assert "retrieval_grounding_enabled" in first_task
    assert first_task["retrieved_primary_clause_id"] == first_task["clause_id"]
    assert first_task["retrieval_policy"]
    assert "allowed_output_statuses" in first_task
    assert "evidence_id_count" in first_task

    assert compact["ai_execution"]["adapter_id"] == "abstain/no_model_configured"
    assert compact["ai_execution"]["summary"]["accepted_finding_count"] == 0
    assert "fail-closed" in compact["ai_execution"]["summary"]["execution_note"]
    assert compact["ai_execution"]["execution_manifest"]["task_count"] == report["ai_execution"]["input_task_count"]
    assert compact["ai_execution"]["execution_manifest"]["outcome_counts"]
    assert compact["ai_execution"]["execution_manifest"]["records"]
    assert compact["ai_execution"]["execution_manifest"]["records"][0]["outcome"]
    assert compact["ai_layer_readiness"]["ready_for_scoring"] is True
    assert compact["ai_scoring_gate"]["scoring_accepted_ai_finding_count"] == 0
    assert "ai_review_observations" in compact
    assert "ai_finding_merge" in compact
    assert compact["ai_scoring_gate_validation"]["valid"] is True
    assert compact["summary"]["ai_layer_readiness"]["scoring_ready_layer_count"] == 6


def test_compact_report_preserves_supporting_accessibility_evidence_links() -> None:
    report = build_json_report(
        {
            "url": "https://example.gov.in/",
            "status": "completed",
            "findings": [],
            "external_accessibility_analyses": [
                {
                    "engine": "axe-core",
                    "status": "pass",
                    "page_url": "https://example.gov.in/",
                    "rules": [
                        {
                            "rule_id": "html-has-lang",
                            "engine": "axe-core",
                            "status": "pass",
                            "title": "The html element must have a lang attribute",
                            "page_url": "https://example.gov.in/",
                            "related_gigw_clauses": ["A38"],
                            "wcag_success_criteria": ["3.1.1"],
                            "nodes": [{"target": ["html"]}],
                        }
                    ],
                }
            ],
        }
    )
    compact = build_compact_json_report(report)

    links = {
        link["clause_id"]: link
        for link in compact["evidence_graph"]["clause_evidence_links"]
    }

    assert "A38" in links
    assert links["A38"]["mapping_basis"] == "external_accessibility_wcag_supporting_evidence"
    assert compact["evidence_graph"]["evidence_items"]


def test_json_report_exposes_manual_and_critical_findings() -> None:
    report = build_json_report(_audit_result())

    manual_ids = {finding["clause_id"] for finding in report["summary"]["manual_review_required"]}
    critical_ids = {finding["clause_id"] for finding in report["summary"]["critical_failures"]}

    assert "Q01" in manual_ids
    assert "Q21" in critical_ids
    assert "quality" in report["findings_by_domain"]

    q01 = next(finding for finding in report["findings"] if finding["clause_id"] == "Q01")
    assert q01["severity"] == "critical"
    assert q01["official_importance"] == "critical"
    assert q01["observed_risk_level"] == "manual_review_pending"
    assert q01["is_observed_failure"] is False
    assert "Q01" in {
        finding["clause_id"]
        for finding in report["summary"]["critical_importance_pending_review"]
    }
