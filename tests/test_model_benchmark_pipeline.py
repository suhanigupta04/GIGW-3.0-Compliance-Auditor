from __future__ import annotations

import json
from pathlib import Path

from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.benchmark import load_benchmark_cases
from app.core.config import AppSettings
from scripts.build_local_vlm_benchmark import run as build_vlm_benchmark
from scripts.run_model_benchmark_pipeline import run


def _settings(tmp_path: Path) -> AppSettings:
    return AppSettings(
        project_root=tmp_path,
        data_dir=tmp_path,
        audit_db_path=tmp_path / "audit.sqlite3",
        artifact_root=tmp_path,
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="none",
        ai_endpoint_url=None,
        ai_model_name=None,
        ai_timeout_seconds=1.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )


def _static_vlm_adapter(tmp_path: Path) -> StaticCandidateAIAdapter:
    vlm_summary = build_vlm_benchmark(tmp_path)
    cases = load_benchmark_cases(
        vlm_summary["benchmark_file"],
        require_reviewed=True,
        require_candidate=True,
    )
    return StaticCandidateAIAdapter(
        {
            str(case["task"]["task_id"]): case["candidate"]
            for case in cases
        },
        adapter_id="static/vlm_fixture_expected_candidates",
    )


def test_model_benchmark_pipeline_reports_structural_pass_and_scoring_boundary(tmp_path) -> None:
    summary = run(
        tmp_path,
        vlm_adapter=_static_vlm_adapter(tmp_path),
        settings=_settings(tmp_path),
    )

    assert summary["structural_benchmark_pipeline_passed"] is True
    assert summary["production_ready_for_ai_scoring"] is False
    assert summary["external_model_blocked"] is True
    assert summary["stages"]["local_text_nlp_rag"]["status"] == "passed"
    assert summary["stages"]["vlm_corpus"]["status"] == "passed"
    assert summary["stages"]["local_accessibility_mapping"]["status"] == "passed"
    assert summary["stages"]["local_accessibility_mapping"]["case_count"] == 12
    assert (
        summary["stages"]["local_accessibility_mapping"]["results"][
            "accessibility_ready_for_scoring"
        ]
        is True
    )
    assert summary["stages"]["local_browser_judgement"]["status"] == "passed"
    assert summary["stages"]["local_browser_judgement"]["browser_clause_count"] == 27
    assert summary["stages"]["local_document_judgement"]["status"] == "passed"
    assert summary["stages"]["local_document_judgement"]["document_clause_count"] == 9
    assert summary["stages"]["vlm_adapter"]["status"] == "passed"
    assert summary["stages"]["vlm_adapter"]["results"]["suite_passed"] is True
    assert summary["stages"]["vlm_adapter"]["results"]["vlm_ready_for_scoring"] is True
    assert summary["combined_layer_readiness"]["summary"]["ready_layer_count"] == 6
    assert summary["combined_layer_readiness"]["summary"]["ready_layer_ids"] == [
        "rag_mapping",
        "nlp_judgement",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    ]
    assert summary["combined_layer_readiness"]["summary"]["blocked_layer_ids"] == []

    report = json.loads((tmp_path / "model_benchmark_pipeline_report.json").read_text())
    assert report["schema_version"] == "1.0"
    assert report["integrity_note"]
    readiness = json.loads((tmp_path / "model_layer_readiness_summary.json").read_text())
    assert readiness["summary"] == summary["combined_layer_readiness"]["summary"]


def test_model_benchmark_pipeline_blocks_external_model_when_adapter_is_not_configured(tmp_path) -> None:
    summary = run(tmp_path, settings=_settings(tmp_path))

    assert summary["structural_benchmark_pipeline_passed"] is True
    assert summary["external_model_blocked"] is True
    assert summary["production_ready_for_ai_scoring"] is False
    assert summary["stages"]["local_accessibility_mapping"]["status"] == "passed"
    assert summary["stages"]["local_browser_judgement"]["status"] == "passed"
    assert summary["stages"]["local_document_judgement"]["status"] == "passed"
    assert summary["stages"]["vlm_adapter"]["status"] == "blocked"
    assert summary["stages"]["vlm_adapter"]["results"]["model_preflight_ready"] is False
    assert summary["stages"]["vlm_adapter"]["results"]["visual_packaging_passed"] is True
    assert summary["combined_layer_readiness"]["summary"]["ready_layer_count"] == 5
    assert summary["combined_layer_readiness"]["summary"]["blocked_layer_ids"] == [
        "vlm_judgement",
    ]
