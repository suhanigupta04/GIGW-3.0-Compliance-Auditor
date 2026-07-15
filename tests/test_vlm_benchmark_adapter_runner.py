from __future__ import annotations

import json

from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.benchmark import load_benchmark_cases
from app.ai.visual_benchmark_fixtures import (
    VLM_BENCHMARK_CLAUSE_IDS,
    write_local_vlm_benchmark,
)
from app.core.config import AppSettings
from scripts.run_local_vlm_benchmark_adapter import run


def test_local_vlm_adapter_runner_writes_packaging_suite_and_readiness_reports(tmp_path) -> None:
    benchmark_file = tmp_path / "local_vlm_reviewed_regression_v1.json"
    settings = AppSettings(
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
    write_local_vlm_benchmark(benchmark_file, tmp_path / "visual_assets", settings=settings)
    cases = load_benchmark_cases(
        benchmark_file,
        require_reviewed=True,
        require_candidate=True,
    )
    adapter = StaticCandidateAIAdapter(
        {
            str(case["task"]["task_id"]): case["candidate"]
            for case in cases
        },
        adapter_id="static/vlm_fixture_expected_candidates",
    )

    summary = run(benchmark_file, tmp_path, adapter=adapter, settings=settings)

    expected_case_count = len(VLM_BENCHMARK_CLAUSE_IDS) + 2
    assert summary["case_count"] == expected_case_count
    assert summary["adapter_id"] == "static/vlm_fixture_expected_candidates"
    assert summary["results"]["model_preflight_ready"] is True
    assert summary["results"]["visual_packaging_passed"] is True
    assert summary["results"]["suite_passed"] is True
    assert summary["results"]["adapter_summary"]["benchmark_pass_rate"] == 1.0
    assert summary["results"]["vlm_ready_for_scoring"] is True

    packaging = json.loads((tmp_path / "local_vlm_visual_packaging_report.json").read_text())
    assert packaging["passed"] is True
    assert packaging["visual_input_count"] == expected_case_count
    assert packaging["embedded_input_count"] == expected_case_count
    assert all(record["sha256"] for record in packaging["records"])

    preflight = json.loads((tmp_path / "local_vlm_model_preflight_report.json").read_text())
    assert preflight["ready_to_benchmark"] is True
    assert preflight["checks"]["kind"] == "provided_test_adapter"

    readiness = json.loads((tmp_path / "local_vlm_layer_readiness.json").read_text())
    assert readiness["layer_id"] == "vlm_judgement"
    assert readiness["ready_for_scoring"] is True
    assert readiness["violations"] == []


def test_local_vlm_adapter_runner_fails_fast_when_model_preflight_fails(tmp_path) -> None:
    benchmark_file = tmp_path / "local_vlm_reviewed_regression_v1.json"
    settings = AppSettings(
        project_root=tmp_path,
        data_dir=tmp_path,
        audit_db_path=tmp_path / "audit.sqlite3",
        artifact_root=tmp_path,
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="ollama_vision_json",
        ai_endpoint_url="http://127.0.0.1:9",
        ai_model_name="llava",
        ai_timeout_seconds=0.1,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )
    write_local_vlm_benchmark(benchmark_file, tmp_path / "visual_assets", settings=settings)

    summary = run(benchmark_file, tmp_path, settings=settings)

    assert summary["results"]["model_preflight_ready"] is False
    assert summary["results"]["preflight_blocked_execution"] is True
    assert summary["adapter_id"] == "abstain/vlm_model_preflight_failed"
    assert summary["results"]["adapter_summary"]["adapter_error_count"] == 0
    assert summary["results"]["vlm_ready_for_scoring"] is False
