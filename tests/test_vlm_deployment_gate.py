from __future__ import annotations

import json
from pathlib import Path

from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.benchmark import load_benchmark_cases
from app.ai.visual_benchmark_fixtures import write_local_vlm_benchmark
from app.core.config import AppSettings
from scripts.prepare_vlm_deployment import build_vlm_deployment_gate, run_cli


def _settings(tmp_path: Path, *, adapter: str = "none") -> AppSettings:
    return AppSettings(
        project_root=tmp_path,
        data_dir=tmp_path,
        audit_db_path=tmp_path / "audit.sqlite3",
        artifact_root=tmp_path,
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter=adapter,
        ai_endpoint_url="http://127.0.0.1:11434" if adapter != "none" else None,
        ai_model_name="llava" if adapter != "none" else None,
        ai_timeout_seconds=1.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )


def _static_vlm_adapter(tmp_path: Path) -> StaticCandidateAIAdapter:
    benchmark_file = tmp_path / "local_vlm_reviewed_regression_v1.json"
    write_local_vlm_benchmark(benchmark_file, tmp_path / "visual_assets", settings=_settings(tmp_path))
    cases = load_benchmark_cases(
        benchmark_file,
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


def test_vlm_deployment_gate_blocks_provided_test_adapter_for_production(tmp_path) -> None:
    gate = build_vlm_deployment_gate(
        tmp_path,
        adapter=_static_vlm_adapter(tmp_path),
        settings=_settings(tmp_path),
    )

    assert gate["status"] == "blocked"
    assert gate["ready_for_production_scoring"] is False
    assert "provided_test_adapter_is_not_a_production_model" in gate["blocked_reasons"]
    assert gate["results"]["suite_passed"] is True
    assert gate["results"]["vlm_ready_for_scoring"] is True

    report = json.loads((tmp_path / "vlm_deployment_gate_report.json").read_text())
    assert report["schema_version"] == "1.0"
    assert report["integrity_note"]


def test_vlm_deployment_gate_blocks_missing_configured_model(tmp_path) -> None:
    gate = build_vlm_deployment_gate(tmp_path, settings=_settings(tmp_path))

    assert gate["status"] == "blocked"
    assert gate["ready_for_production_scoring"] is False
    assert "configured_vlm_model_not_ready" in gate["blocked_reasons"]
    assert "vlm_layer_readiness_gate_failed" in gate["blocked_reasons"]
    assert gate["reports"]["deployment_gate"].endswith("vlm_deployment_gate_report.json")
    assert any("prepare_vlm_deployment.py" in command for command in gate["powershell_next_commands"])


def test_vlm_deployment_gate_cli_strict_returns_failure_when_blocked(tmp_path, capsys) -> None:
    exit_code = run_cli(["--output-dir", str(tmp_path), "--strict"])

    output = capsys.readouterr().out
    assert exit_code == 1
    assert '"status": "blocked"' in output
