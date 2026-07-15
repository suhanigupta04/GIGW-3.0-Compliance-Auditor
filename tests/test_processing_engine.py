from pathlib import Path

from app.accessibility.browser_evidence import build_clause_targeted_browser_evidence
from app.ai.factory import build_ai_adapter_from_settings
from app.ai.benchmark_readiness import load_configured_ai_layer_readiness
from app.core.config import AppSettings
from app.core.config import get_settings
from app.evidence.vlm_manifest import build_vlm_screenshot_manifest
from app.engine.processing_engine import run_processing_engine


def _audit_result() -> dict:
    page = {
        "requested_url": "https://example.gov.in/",
        "final_url": "https://example.gov.in/",
        "status": "completed",
        "source": "seed",
        "signals": {
            "title": "Example Government Portal",
            "language": "en",
            "meta_description": "Example public service portal",
            "has_last_updated": True,
            "last_updated_dates": [
                {"raw_date": "22 June 2026", "normalized_date": "2026-06-22"}
            ],
            "has_skip_navigation": True,
            "skip_navigation_target_valid": True,
            "has_search": True,
            "has_sitemap_link": True,
            "has_nav": True,
            "has_header": True,
            "has_footer": True,
            "has_main_landmark": True,
            "under_construction_indicators": [],
            "links": [
                {
                    "href": "https://example.gov.in/",
                    "text": "Home",
                    "is_internal": True,
                }
            ],
            "document_links": [],
            "heading_structure": {"h1_count": 1, "skipped_heading_levels": []},
        },
    }
    crawl = {
        "requested_url": "https://example.gov.in/",
        "status": "completed",
        "stop_reason": "queue_exhausted",
        "frontier_url_count": 0,
        "discovered_url_count": 1,
        "limits_reached": [],
        "page_status_counts": {"completed": 1},
        "robots": {"status": "loaded", "allowed": True},
        "sitemap_urls": [],
        "pages": [page],
    }
    return {
        "url": "https://example.gov.in/",
        "audit_mode": "readiness",
        "crawl": crawl,
        "site_signals": {
            "page_count": 1,
            "completed_page_count": 1,
            "document_inventory": [],
            "duplicate_document_groups": [],
        },
        "document_evidence_plan": {
            "schema_version": "1.0",
            "status": "not_requested",
            "documents": [],
            "summary": {"document_count": 0},
        },
        "link_check": {"schema_version": "1.0", "summary": {"checked_link_count": 1}},
        "security_evidence": {
            "schema_version": "1.0",
            "headers": {"strict_transport_security": "max-age=31536000"},
        },
    }


def test_processing_engine_builds_single_accountable_engine_path() -> None:
    outputs = run_processing_engine(_audit_result(), audit_mode="readiness")

    assert outputs["clause_execution"]["final_finding_count"] == len(outputs["findings"])
    assert outputs["execution_plan"]["clause_count"] == 88
    assert outputs["execution_plan_validation"]["valid"] is True
    assert outputs["ai_task_plan"]["schema_version"] == "1.0"
    assert outputs["ai_task_readiness"]["task_count"] == outputs["ai_task_plan"]["task_count"]
    assert outputs["ai_task_readiness"]["summary"]["blocked_task_count"] == outputs["ai_task_plan"]["blocked_task_count"]
    assert outputs["ai_execution"]["schema_version"] == "1.0"
    assert outputs["ai_model_deployment"]["schema_version"] == "1.0"
    assert outputs["ai_model_deployment"]["ready_for_scoring"] is False
    assert outputs["ai_scoring_gate_validation"]["valid"] is True
    assert outputs["ai_review_observations"]["summary"]["observation_count"] >= 0
    assert outputs["engine_assessment"]["decision_summary"]["official_clause_count"] == 88
    assert outputs["audit_engine_ledger"]["clause_count"] == 88
    assert outputs["engine_coverage_matrix"]["clause_count"] == 88
    assert outputs["official_clause_mapping"]["official_clause_count"] == 88
    assert outputs["official_clause_mapping"]["mapped_clause_count"] == 88
    assert outputs["official_clause_mapping"]["valid"] is True
    assert outputs["official_clause_mapping"]["summary"]["mapped_all_official_clauses"] is True
    assert outputs["engine_coverage_matrix"]["summary"]["executor_mapped_clause_count"] > 0
    assert outputs["plan_finalization"]["schema_version"] == "1.0"
    assert outputs["score"]["tested_compliance_score"] is not None
    assert outputs["score"]["scored_checks"] >= 3
    assert outputs["engine_assessment"]["decision_summary"]["accepted_final_judgement_clause_count"] >= 20
    assert outputs["engine_trace"]["stage_count"] == 7
    assert outputs["engine_trace"]["stages"][-1]["stage"] == "scoring"


def test_processing_engine_does_not_emit_placeholder_findings_for_unimplemented_clauses() -> None:
    outputs = run_processing_engine(_audit_result(), audit_mode="readiness")

    assert all(
        not finding.get("metadata", {}).get("missing_adapter_record")
        for finding in outputs["findings"]
    )
    assert all(
        finding.get("evidence_locations")
        for finding in outputs["engine_assessment"]["accepted_findings"]
        if finding.get("status") in {"pass", "fail", "not_applicable", "partial"}
    )


def test_processing_engine_keeps_ai_outputs_out_of_score_without_benchmarks() -> None:
    outputs = run_processing_engine(_audit_result(), audit_mode="readiness")

    assert outputs["benchmark_ai_layer_readiness"] is None
    assert outputs["ai_layer_readiness"]["ready_for_scoring"] is False
    assert outputs["ai_model_deployment"]["summary"]["ready_layer_count"] == 0
    assert outputs["ai_scoring_gate"]["scoring_accepted_ai_finding_count"] == 0
    assert outputs["ai_review_observations"]["summary"]["accepted_for_scoring_count"] == 0
    assert outputs["ai_finding_merge"]["merged_ai_finding_count"] == 0
    assert outputs["score"]["final_gigw_score_publishable"] is False


def test_processing_engine_accepts_mapped_axe_violations_beyond_hardcoded_subset() -> None:
    audit_result = _audit_result()
    audit_result["external_accessibility_analyses"] = [
        {
            "page_url": "https://example.gov.in/",
            "rules": [
                {
                    "engine": "axe-core",
                    "rule_id": "sensory-characteristics",
                    "title": "Sensory Characteristics",
                    "status": "violation",
                    "related_gigw_clauses": ["A09"],
                    "wcag_success_criteria": ["1.3.3"],
                    "page_url": "https://example.gov.in/",
                    "nodes": [
                        {
                            "target": ["#continue"],
                            "failure_summary": "Instruction relies only on visual/sensory position.",
                        }
                    ],
                }
            ],
        }
    ]

    outputs = run_processing_engine(audit_result, audit_mode="readiness")
    accepted_a09 = [
        finding
        for finding in outputs["engine_assessment"]["accepted_findings"]
        if finding.get("clause_id") == "A09"
    ]
    rejected_a09 = [
        finding
        for finding in outputs["engine_assessment"]["rejected_findings"]
        if finding.get("clause_id") == "A09"
    ]

    assert accepted_a09
    assert accepted_a09[0]["status"] == "fail"
    assert accepted_a09[0]["method"] == "accessibility_engine"
    assert rejected_a09 == []
    assert "A09" in outputs["engine_assessment"]["decision_summary"]["judged_clause_ids"]


def test_processing_engine_accepts_direct_axe_pass_when_required_evidence_exists() -> None:
    audit_result = _audit_result()
    audit_result["rendered_pages"] = [
        {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "text_sample": "Example Government Portal",
            "accessibility_snapshot": {"role": "WebArea", "name": "Example Government Portal"},
        }
    ]
    audit_result["external_accessibility_analyses"] = [
        {
            "page_url": "https://example.gov.in/",
            "rules": [
                {
                    "engine": "axe-core",
                    "rule_id": "aria-required-attr",
                    "title": "Required ARIA attributes",
                    "status": "pass",
                    "related_gigw_clauses": ["A14"],
                    "wcag_success_criteria": ["1.4.3"],
                    "page_url": "https://example.gov.in/",
                    "nodes": [],
                }
            ],
        }
    ]

    outputs = run_processing_engine(audit_result, audit_mode="readiness")
    accepted_a14 = [
        finding
        for finding in outputs["engine_assessment"]["accepted_findings"]
        if finding.get("clause_id") == "A14"
    ]

    assert accepted_a14
    assert accepted_a14[0]["status"] == "pass"
    assert accepted_a14[0]["method"] == "accessibility_engine"
    assert accepted_a14[0]["confidence"] <= 0.9


def test_processing_engine_merges_benchmark_ready_local_engine_findings() -> None:
    readiness = {
        "layers": {
            "rag_mapping": {"ready_for_scoring": True, "violations": []},
            "nlp_judgement": {"ready_for_scoring": True, "violations": []},
            "vlm_judgement": {"ready_for_scoring": False, "violations": ["vlm blocked"]},
            "browser_judgement": {"ready_for_scoring": True, "violations": []},
            "accessibility_mapping": {"ready_for_scoring": True, "violations": []},
            "document_judgement": {"ready_for_scoring": True, "violations": []},
        }
    }
    settings = AppSettings(
        project_root=Path.cwd(),
        data_dir=Path.cwd() / "data",
        audit_db_path=Path.cwd() / "data" / "audit.sqlite3",
        artifact_root=Path.cwd() / "data" / "audit_artifacts",
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="local_engine",
        ai_endpoint_url=None,
        ai_model_name=None,
        ai_timeout_seconds=1.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )

    outputs = run_processing_engine(
        _audit_result(),
        audit_mode="readiness",
        ai_adapter=build_ai_adapter_from_settings(settings),
        benchmark_readiness=readiness,
    )

    assert outputs["ai_task_plan"]["ready_task_count"] > 0
    assert outputs["ai_execution"]["summary"]["accepted_finding_count"] > 0
    assert outputs["ai_scoring_gate"]["scoring_accepted_ai_finding_count"] > 0
    assert outputs["ai_finding_merge"]["merged_ai_finding_count"] > 0
    assert outputs["ai_layer_readiness"]["summary"]["scoring_ready_layer_count"] == 5
    assert outputs["ai_model_deployment"]["summary"]["ready_layer_count"] == 5
    assert "vlm_judgement" in outputs["ai_model_deployment"]["summary"]["blocked_layer_ids"]
    assert any(
        finding.get("metadata", {}).get("ai_task_id")
        for finding in outputs["engine_assessment"]["accepted_findings"]
    )


def test_processing_engine_executes_benchmark_ready_visual_layer_when_screenshots_exist() -> None:
    audit_result = _audit_result()
    audit_result["rendered_pages"] = [
        {
            "status": "completed",
            "requested_url": "https://example.gov.in/",
            "final_url": "https://example.gov.in/",
            "screenshot_path": "data/benchmarks/visual_assets/q01_identity_present.png",
            "viewport_name": "desktop",
            "viewport": {"width": 960, "height": 540},
            "text_sample": "Example Government Portal Ministry of Example",
            "title": "Example Government Portal",
            "language": "en",
            "images": [{"src": "/logo.png", "alt": "Government of India logo"}],
            "rendered_signals": {
                "visual_identity_candidates": [
                    {"src": "/logo.png", "alt": "Government of India logo", "score": 1}
                ]
            },
        }
    ]
    audit_result["render_target_manifest"] = {
        "targets": [{"url": "https://example.gov.in/", "page_types": ["homepage"]}]
    }
    audit_result["vlm_screenshot_manifest"] = build_vlm_screenshot_manifest(
        audit_result["rendered_pages"],
        audit_result["render_target_manifest"],
    )

    outputs = run_processing_engine(
        audit_result,
        audit_mode="readiness",
        ai_adapter=build_ai_adapter_from_settings(get_settings()),
        benchmark_readiness=load_configured_ai_layer_readiness(),
    )

    vlm_findings = [
        finding
        for finding in outputs["ai_execution"]["accepted_findings"]
        if finding.get("method") == "vlm"
    ]

    assert outputs["ai_layer_readiness"]["layers"]["vlm_judgement"]["ready_for_scoring"] is True
    assert outputs["ai_scoring_gate"]["scoring_accepted_ai_finding_count"] >= len(vlm_findings)
    assert len(vlm_findings) == 11
    assert set(outputs["ai_finding_merge"]["merged_clause_ids"]) >= {
        "Q01",
        "Q02",
        "Q23",
        "A01",
        "A02",
        "A03",
        "A04",
        "A05",
        "A06",
        "A12",
        "A16",
    }


def test_processing_engine_accepts_complete_scope_responsive_browser_findings() -> None:
    audit_result = _audit_result()
    audit_result["rendered_pages"] = [
        {
            "requested_url": "https://example.gov.in/",
            "final_url": "https://example.gov.in/",
            "status": "completed",
            "language": "en",
            "headings": [{"level": 1, "text": "Example Government Portal"}],
            "landmarks": [{"tag": "main", "role": "main"}],
            "forms": [],
            "buttons": [],
            "media_elements": [],
            "interaction_trace": {
                "status": "completed",
                "tab_sequence": [{"step": 1, "tag": "a", "text": "Home"}],
                "unique_focus_targets": 1,
                "safe_interaction_candidates": [],
                "safe_toggle_results": [],
            },
            "responsive_snapshots": [
                {
                    "name": "narrow_320",
                    "viewport": {"width": 320, "height": 640},
                    "layout": {"horizontal_overflow": False},
                }
            ],
            "dom_summary": {
                "focusable_count": 1,
                "document_language": "en",
                "timer_region_count": 0,
                "meta_refresh_count": 0,
                "countdown_text_candidate_count": 0,
                "rapid_animation_candidate_count": 0,
            },
            "browser_scenarios": [
                {
                    "name": "css_disabled",
                    "related_gigw_clauses": ["Q16"],
                    "layout": {"horizontal_overflow": False, "visible_text_length": 100},
                }
            ],
        }
    ]
    audit_result["browser_evidence"] = build_clause_targeted_browser_evidence(
        audit_result["rendered_pages"]
    )

    outputs = run_processing_engine(audit_result, audit_mode="readiness")
    accepted = {
        finding["clause_id"]: finding
        for finding in outputs["engine_assessment"]["accepted_findings"]
    }
    rejected_clause_ids = {
        rejected["clause_id"]
        for rejected in outputs["engine_assessment"]["rejected_findings"]
    }

    assert accepted["Q15"]["status"] == "pass"
    assert accepted["A17"]["status"] == "pass"
    assert accepted["L06"]["status"] == "pass"
    assert {"Q15", "A17", "L06"}.isdisjoint(rejected_clause_ids)
