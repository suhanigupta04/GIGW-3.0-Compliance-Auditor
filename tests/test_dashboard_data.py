from types import SimpleNamespace

from app.ui.dashboard_data import (
    active_audit_id_from_runs,
    ai_layer_readiness_rows_for_report,
    ai_summary_for_report,
    ai_task_rows_for_report,
    axe_rows_for_report,
    clause_ledger_rows_for_report,
    clause_rows_for_findings,
    decision_summary_for_report,
    foundation_layer_rows_for_dashboard,
    foundation_summary_for_dashboard,
    latest_audit_id_from_runs,
    progress_snapshot,
    run_duration_label,
    score_for_display,
    should_clear_selected_audit_on_fresh_route,
    should_clear_selected_audit_on_url_change,
)


def test_score_for_display_backfills_tested_score_for_old_report() -> None:
    report = {
        "audit": {"score": {"compliance_score": None}},
        "findings": [
            {
                "clause_id": "Q05",
                "status": "pass",
                "severity": "major",
                "automatable": True,
            },
            {
                "clause_id": "Q21",
                "status": "fail",
                "severity": "critical",
                "automatable": True,
            },
            {
                "clause_id": "Q01",
                "status": "manual",
                "severity": "critical",
                "automatable": False,
            },
        ],
    }

    score = score_for_display(report)

    assert score["tested_compliance_score"] == 50
    assert score["compliance_score"] == 50
    assert score["tested_score_denominator"] == 2
    assert score["critical_failures"] == 1


def test_url_input_change_clears_selected_audit_only_when_needed() -> None:
    assert should_clear_selected_audit_on_url_change(
        "https://old.gov.in/",
        "https://new.gov.in/",
        "ar_123",
    ) is True
    assert should_clear_selected_audit_on_url_change(
        "https://old.gov.in/",
        "https://old.gov.in/",
        "ar_123",
    ) is False
    assert should_clear_selected_audit_on_url_change(
        "https://old.gov.in/",
        "https://new.gov.in/",
        None,
    ) is False
    assert should_clear_selected_audit_on_url_change("", "https://new.gov.in/", "ar_123") is True
    assert should_clear_selected_audit_on_url_change("https://old.gov.in/", "", "ar_123") is False


def test_clean_dashboard_route_clears_stale_selected_audit() -> None:
    assert should_clear_selected_audit_on_fresh_route("ar_previous", None) is True
    assert should_clear_selected_audit_on_fresh_route("ar_previous", "") is True
    assert should_clear_selected_audit_on_fresh_route("ar_previous", "ar_current") is False
    assert should_clear_selected_audit_on_fresh_route(None, None) is False


def test_progress_snapshot_separates_primary_crawl_from_rendered_route_crawl() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "crawl_page_crawled",
                "message": "Primary page crawled.",
                "metadata": {
                    "source": "primary",
                    "completed_pages": 100,
                    "attempted_pages": 102,
                    "max_pages": 100,
                    "queued_urls": 400,
                    "final_url": "https://example.gov.in/",
                },
                "created_at": "2026-06-22T01:00:00+00:00",
            },
            {
                "event_type": "crawl_page_crawled",
                "message": "Rendered route discovered.",
                "metadata": {
                    "source": "rendered_link",
                    "completed_pages": 25,
                    "attempted_pages": 27,
                    "max_pages": 25,
                    "queued_urls": 18,
                    "final_url": "https://example.gov.in/about",
                },
                "created_at": "2026-06-22T01:10:00+00:00",
            },
        ],
        {
            "pages": [{"status": "completed"} for _ in range(100)],
            "stop_reason": "max_pages_reached",
            "config": {"max_pages": 100},
        },
    )

    assert snapshot["primary_completed_pages"] == 100
    assert snapshot["primary_stop_reason"] == "max_pages_reached"
    assert snapshot["phase_label"] == "Supplemental rendered-route crawl"
    assert snapshot["phase_completed_pages"] == 25
    assert snapshot["phase_progress_value"] == 0.95


def test_progress_snapshot_marks_finished_phase_complete() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "crawl_page_crawled",
                "metadata": {"completed_pages": 25, "max_pages": 25},
            },
            {"event_type": "finished", "message": "Audit complete."},
        ]
    )

    assert snapshot["phase_progress_value"] == 1.0


def test_progress_snapshot_shows_render_stage_without_resetting_to_crawl_labels() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "crawl_page_crawled",
                "metadata": {
                    "source": "primary",
                    "completed_pages": 100,
                    "attempted_pages": 100,
                    "max_pages": 100,
                },
            },
            {
                "event_type": "render_started",
                "message": "Rendered-page evidence capture started.",
                "metadata": {"max_pages": 15, "cross_browser_pages": 5},
            },
        ],
        {
            "pages": [{"status": "completed"} for _ in range(100)],
            "stop_reason": "max_pages_reached",
            "config": {"max_pages": 100},
        },
    )

    assert snapshot["phase_label"] == "Rendered browser capture"
    assert snapshot["phase_unit"] == "render targets"
    assert snapshot["phase_attempted_pages"] == 25
    assert snapshot["phase_waiting_label"] == "Targets planned"
    assert snapshot["phase_progress_value"] >= 0.4
    assert snapshot["primary_completed_pages"] == 100


def test_progress_snapshot_shows_render_attempt_progress() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "crawl_page_crawled",
                "metadata": {
                    "source": "primary",
                    "completed_pages": 100,
                    "attempted_pages": 100,
                    "max_pages": 100,
                },
            },
            {
                "event_type": "render_attempt_finished",
                "message": "Rendered capture attempt 3/25 finished.",
                "metadata": {
                    "completed_attempts": 3,
                    "planned_render_attempt_count": 25,
                    "target_url": "https://example.gov.in/contact",
                    "browser_engine": "chromium",
                    "status": "completed",
                },
            },
        ],
        {
            "pages": [{"status": "completed"} for _ in range(100)],
            "stop_reason": "max_pages_reached",
            "config": {"max_pages": 100},
        },
    )

    assert snapshot["phase_label"] == "Rendered browser capture"
    assert snapshot["phase_unit"] == "render attempts"
    assert snapshot["phase_completed_pages"] == 3
    assert snapshot["phase_attempted_pages"] == 25
    assert snapshot["phase_waiting_pages"] == 22
    assert snapshot["phase_waiting_label"] == "Attempts remaining"


def test_progress_snapshot_shows_render_skip_after_runtime_block() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "render_skipped_after_environment_block",
                "metadata": {
                    "completed_attempts": 1,
                    "planned_render_attempt_count": 25,
                    "remaining_attempt_count": 24,
                },
            }
        ]
    )

    assert snapshot["phase_label"] == "Rendered browser capture"
    assert snapshot["phase_completed_pages"] == 1
    assert snapshot["phase_attempted_pages"] == 25
    assert snapshot["phase_waiting_pages"] == 24
    assert snapshot["phase_waiting_label"] == "Skipped after runtime block"


def test_progress_snapshot_shows_post_render_document_and_artifact_stages() -> None:
    document_snapshot = progress_snapshot(
        [
            {
                "event_type": "document_fetch_finished",
                "metadata": {
                    "processed_count": 16,
                    "planned_count": 25,
                    "remaining_count": 9,
                },
            }
        ]
    )
    artifact_snapshot = progress_snapshot(
        [
            {
                "event_type": "artifact_write_started",
                "metadata": {
                    "document_count": 16,
                    "html_snapshot_count": 100,
                    "screenshot_count": 25,
                    "text_snapshot_count": 100,
                },
            }
        ]
    )

    assert document_snapshot["phase_label"] == "Document evidence fetch"
    assert document_snapshot["phase_unit"] == "documents"
    assert document_snapshot["phase_completed_pages"] == 16
    assert document_snapshot["phase_waiting_pages"] == 9
    assert artifact_snapshot["phase_label"] == "Artifact storage"
    assert artifact_snapshot["phase_unit"] == "artifacts"
    assert artifact_snapshot["phase_attempted_pages"] == 241
    assert artifact_snapshot["phase_progress_value"] >= 0.98


def test_progress_snapshot_shows_backend_stage_without_page_events() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "processing_engine_started",
                "message": "Audit processing engine started.",
                "metadata": {"seed_finding_count": 40},
            }
        ]
    )

    assert snapshot["has_page_progress"] is True
    assert snapshot["phase_label"] == "Clause processing engine"
    assert snapshot["phase_unit"] == "stage"
    assert snapshot["phase_progress_value"] >= 0.86


def test_progress_snapshot_shows_rendered_seed_fallback_stage() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "rendered_seed_fallback_started",
                "message": "HTTP crawl collected zero HTML pages; rendered browser seed fallback started.",
                "metadata": {"requested_url": "https://example.gov.in/"},
            }
        ]
    )

    assert snapshot["has_page_progress"] is True
    assert snapshot["phase_label"] == "Browser seed recovery"
    assert snapshot["phase_unit"] == "stage"
    assert snapshot["phase_progress_value"] >= 0.36


def test_progress_snapshot_shows_rendered_route_stage_without_resetting_primary_crawl() -> None:
    snapshot = progress_snapshot(
        [
            {
                "event_type": "crawl_page_crawled",
                "metadata": {
                    "source": "primary",
                    "completed_pages": 100,
                    "attempted_pages": 100,
                    "max_pages": 100,
                    "final_url": "https://example.gov.in/",
                },
            },
            {
                "event_type": "rendered_route_crawl_finished",
                "metadata": {
                    "completed_page_count": 12,
                    "attempted_page_count": 12,
                    "max_pages": 25,
                },
            },
        ],
        {
            "pages": [{"status": "completed"} for _ in range(100)],
            "stop_reason": "max_pages_reached",
            "config": {"max_pages": 100},
        },
    )

    assert snapshot["phase_label"] == "Rendered-route acquisition"
    assert snapshot["phase_completed_pages"] == 12
    assert snapshot["primary_completed_pages"] == 100
    assert snapshot["phase_progress_value"] >= 0.63


def test_clause_rows_show_a_single_developer_facing_row_per_clause() -> None:
    rows = clause_rows_for_findings(
        [
            {
                "clause_id": "Q01",
                "domain": "quality",
                "status": "manual",
                "severity": "critical",
                "method": "vlm",
                "confidence": 0.4,
                "title": "Government emblem/logo prominently displayed",
                "evidence": "Visual confirmation required.",
            }
        ]
    )

    assert rows[0]["Status"] == "MANUAL"
    assert rows[0]["Clause"] == "Q01"
    assert "Official importance" not in rows[0]
    assert rows[0]["Finding records"] == 1


def test_clause_ledger_rows_expose_all_clause_engine_state() -> None:
    rows = clause_ledger_rows_for_report(
        {
            "audit_engine_ledger": {
                "rows": [
                    {
                        "clause_id": "Q05",
                        "domain": "quality",
                        "decision_state": "scored",
                        "primary_method": "rule",
                        "implementation_status": "implemented",
                        "execution_allowed": True,
                        "accepted_finding_count": 1,
                        "rejected_finding_count": 0,
                        "ai_ready": False,
                        "evidence_id_count": 3,
                        "missing_evidence_channels": [],
                        "title": "Last updated date",
                    },
                    {
                        "clause_id": "Q01",
                        "domain": "quality",
                        "decision_state": "limited_evidence",
                        "primary_method": "vlm",
                        "implementation_status": "partially_implemented",
                        "execution_allowed": True,
                        "accepted_finding_count": 0,
                        "rejected_finding_count": 1,
                        "ai_ready": True,
                        "evidence_id_count": 2,
                        "missing_evidence_channels": ["visual_model_output"],
                        "title": "Visual identity",
                    },
                ]
            }
        }
    )

    assert rows == [
        {
            "Clause": "Q05",
            "Domain": "quality",
            "Decision state": "scored",
            "Method": "rule",
            "Implementation": "implemented",
            "Execution allowed": "yes",
            "Accepted findings": 1,
            "Rejected findings": 0,
            "AI ready": "no",
            "Evidence IDs": 3,
            "Missing channels": "",
            "Title": "Last updated date",
        },
        {
            "Clause": "Q01",
            "Domain": "quality",
            "Decision state": "limited_evidence",
            "Method": "vlm",
            "Implementation": "partially_implemented",
            "Execution allowed": "yes",
            "Accepted findings": 0,
            "Rejected findings": 1,
            "AI ready": "yes",
            "Evidence IDs": 2,
            "Missing channels": "visual_model_output",
            "Title": "Visual identity",
        },
    ]


def test_decision_summary_for_report_prefers_engine_decision_accounting() -> None:
    summary = decision_summary_for_report(
        {
            "engine_assessment": {
                "decision_summary": {
                    "official_clause_count": 88,
                    "scored_pass_fail_clause_count": 5,
                    "bounded_observation_clause_count": 40,
                    "backend_evidence_required_clause_count": 8,
                    "checker_not_implemented_clause_count": 7,
                    "decision_note": "Engine-owned accounting.",
                }
            },
            "summary": {
                "engine_assessment": {
                    "final_judgement_clause_count": 1,
                    "bounded_observation_clause_count": 2,
                }
            },
        }
    )

    assert summary["official_clause_count"] == 88
    assert summary["scored_pass_fail_clause_count"] == 5
    assert summary["bounded_observation_clause_count"] == 40
    assert summary["backend_evidence_required_clause_count"] == 8
    assert summary["checker_not_implemented_clause_count"] == 7
    assert summary["decision_note"] == "Engine-owned accounting."


def test_decision_summary_for_report_backfills_older_reports() -> None:
    summary = decision_summary_for_report(
        {
            "summary": {
                "engine_assessment": {
                    "official_clause_count": 88,
                    "final_judgement_clause_count": 3,
                    "bounded_observation_clause_count": 12,
                    "rejected_finding_count": 1,
                }
            }
        }
    )

    assert summary["official_clause_count"] == 88
    assert summary["accepted_final_judgement_clause_count"] == 3
    assert summary["bounded_observation_clause_count"] == 12
    assert summary["rejected_clause_count"] == 1


def test_axe_rows_for_report_keeps_only_actionable_engine_results() -> None:
    rows = axe_rows_for_report(
        {
            "external_accessibility_analyses": [
                {
                    "rules": [
                        {
                            "page_url": "https://example.gov.in/",
                            "status": "pass",
                            "rule_id": "html-has-lang",
                            "related_gigw_clauses": ["A03"],
                            "nodes": [],
                        },
                        {
                            "page_url": "https://example.gov.in/",
                            "status": "violation",
                            "impact": "critical",
                            "rule_id": "image-alt",
                            "related_gigw_clauses": ["A01"],
                            "nodes": [{"target": ["img"]}],
                            "title": "Images must have alternate text",
                        },
                    ]
                }
            ]
        }
    )

    assert len(rows) == 1
    assert rows[0]["axe rule"] == "image-alt"
    assert rows[0]["GIGW clauses"] == "A01"
    assert rows[0]["Affected nodes"] == 1


def test_foundation_dashboard_helpers_report_canonical_layers() -> None:
    summary = foundation_summary_for_dashboard()
    rows = foundation_layer_rows_for_dashboard()

    assert summary["valid"] is True
    assert summary["layer_count"] == 6
    assert summary["component_count"] >= 50
    assert summary["missing_required_component_count"] == 0
    assert {row["Layer"] for row in rows} == {
        "knowledge",
        "input_pipeline",
        "evidence_storage",
        "audit_engine",
        "ai_engine",
        "interfaces",
    }


def test_ai_helpers_expose_separate_ai_layer_state_without_full_packets() -> None:
    report = {
        "summary": {
            "ai_task_plan": {
                "retrieval_grounded_task_count": 2,
                "nlp_judgement_task_count": 1,
                "vlm_judgement_task_count": 1,
                "browser_judgement_task_count": 0,
                "accessibility_mapping_task_count": 0,
                "document_judgement_task_count": 1,
                "task_policy": "AI tasks are evidence packets.",
            },
            "ai_execution": {
                "accepted_finding_count": 1,
                "abstention_count": 2,
                "rejected_output_count": 0,
                "skipped_task_count": 3,
                "execution_note": "AI outputs are fail-closed.",
            },
        },
        "ai_task_plan": {
            "task_count": 5,
            "ready_task_count": 2,
            "blocked_task_count": 3,
            "tasks": [
                {
                    "clause_id": "Q09",
                    "primary_method": "nlp",
                    "processing_layers": {
                        "retrieval_grounding": {"enabled": True, "layer": "rag"},
                        "judgement": {"enabled": True, "layer": "nlp"},
                    },
                    "judgement_rubric": {"rubric_id": "nlp_bounded_judgement_v1"},
                    "ready_for_ai": True,
                    "evidence_id_count": 4,
                    "visual_input_count": 1,
                    "allowed_output_statuses": ["pass", "fail", "abstain"],
                    "blocked_reasons": [],
                    "retrieved_primary_clause_id": "Q09",
                    "title": "Public disclosure metadata",
                }
            ],
        },
        "ai_execution": {"adapter_id": "local-rag/test"},
        "ai_scoring_gate": {
            "summary": {
                "scoring_accepted_ai_finding_count": 1,
                "blocked_ai_finding_count": 2,
                "gate_note": "Validated AI findings require benchmark-ready layers.",
            }
        },
        "ai_scoring_gate_validation": {
            "valid": True,
            "error_count": 0,
        },
        "ai_layer_readiness": {
            "summary": {
                "scoring_ready_layer_count": 0,
                "blocked_layer_ids": ["rag_mapping", "nlp_judgement"],
                "readiness_note": "Runtime AI tasks need benchmark validation.",
            },
            "layers": {
                "rag_mapping": {
                    "layer_id": "rag_mapping",
                    "ready_for_scoring": False,
                    "runtime_status": "tasks_generated_but_unbenchmarked",
                    "task_count": 2,
                    "ready_task_count": 1,
                    "blocked_task_count": 1,
                    "accepted_finding_count": 0,
                    "abstention_count": 1,
                    "rejected_output_count": 0,
                    "required_clause_count": 0,
                    "blocking_reasons": ["reviewed_benchmark_corpus_not_attached"],
                }
            },
        },
    }

    summary = ai_summary_for_report(report)
    rows = ai_task_rows_for_report(report)
    readiness_rows = ai_layer_readiness_rows_for_report(report)

    assert summary["task_count"] == 5
    assert summary["ready_task_count"] == 2
    assert summary["retrieval_grounded_task_count"] == 2
    assert summary["nlp_judgement_task_count"] == 1
    assert summary["vlm_judgement_task_count"] == 1
    assert summary["document_judgement_task_count"] == 1
    assert summary["adapter_id"] == "local-rag/test"
    assert summary["accepted_finding_count"] == 1
    assert summary["ai_scoring_ready_layer_count"] == 0
    assert summary["ai_blocked_layer_ids"] == ["rag_mapping", "nlp_judgement"]
    assert summary["ai_readiness_note"] == "Runtime AI tasks need benchmark validation."
    assert summary["ai_scoring_accepted_finding_count"] == 1
    assert summary["ai_scoring_blocked_finding_count"] == 2
    assert summary["ai_scoring_gate_note"] == (
        "Validated AI findings require benchmark-ready layers."
    )
    assert summary["ai_scoring_gate_valid"] is True
    assert summary["ai_scoring_gate_error_count"] == 0
    assert readiness_rows == [
        {
            "Layer": "rag_mapping",
            "Scoring ready": "no",
            "Runtime status": "tasks_generated_but_unbenchmarked",
            "Tasks": 2,
            "Ready tasks": 1,
            "Blocked tasks": 1,
            "Accepted AI findings": 0,
            "Abstentions": 1,
            "Rejected outputs": 0,
            "Required clauses": 0,
            "Blocking reasons": "reviewed_benchmark_corpus_not_attached",
        }
    ]
    assert rows == [
        {
            "Clause": "Q09",
            "Judgement layer": "nlp",
            "Rubric": "nlp_bounded_judgement_v1",
            "Retrieval grounding": "yes",
            "Ready": "yes",
            "Evidence IDs": 4,
            "Visual inputs": 1,
            "Allowed statuses": "pass, fail, abstain",
            "Blocked reasons": "",
            "Retrieved clause": "Q09",
            "Title": "Public disclosure metadata",
        }
    ]


def test_active_audit_id_from_runs_uses_newest_store_order() -> None:
    assert active_audit_id_from_runs([]) is None
    assert active_audit_id_from_runs(
        [
            SimpleNamespace(audit_id="newest", created_at="2026-06-24T10:00:00+00:00"),
            SimpleNamespace(audit_id="older", created_at="2026-06-24T09:00:00+00:00"),
        ]
    ) == "newest"


def test_active_audit_id_from_runs_does_not_depend_on_input_order() -> None:
    assert active_audit_id_from_runs(
        [
            SimpleNamespace(audit_id="older", created_at="2026-06-24T09:00:00+00:00"),
            SimpleNamespace(audit_id="newer", created_at="2026-06-24T10:00:00+00:00"),
        ]
    ) == "newer"


def test_latest_audit_id_from_runs_selects_newest_completed_or_active_run() -> None:
    assert latest_audit_id_from_runs([]) is None
    assert latest_audit_id_from_runs(
        [
            SimpleNamespace(audit_id="older", created_at="2026-06-24T09:00:00+00:00"),
            SimpleNamespace(audit_id="latest", created_at="2026-06-24T11:00:00+00:00"),
            SimpleNamespace(audit_id="middle", created_at="2026-06-24T10:00:00+00:00"),
        ]
    ) == "latest"


def test_run_duration_label_formats_iso_timestamps() -> None:
    assert run_duration_label(
        "2026-06-22T00:00:00+00:00",
        "2026-06-22T01:02:03+00:00",
    ) == "1h 2m"
