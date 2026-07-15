from __future__ import annotations

import json
from pathlib import Path

from app.ai.benchmark_readiness import (
    AILayerReadinessPolicy,
    build_default_ai_layer_readiness_policies,
    build_runtime_ai_layer_status,
    evaluate_ai_layer_readiness,
    evaluate_default_ai_layer_readiness_from_files,
    load_configured_ai_layer_readiness,
)
from app.core.config import AppSettings


def _case(
    case_id: str,
    *,
    clause_id: str = "Q09",
    method: str = "nlp",
    role: str = "nlp_judgement",
    expected_status: str = "partial",
    review_status: str = "reviewed",
) -> dict:
    return {
        "case_id": case_id,
        "review_status": review_status,
        "source": {
            "case_source_type": "real_public_site",
            "task_packet_hash": f"hash-{case_id}",
        },
        "review": {
            "reviewed_by": "reviewer",
            "review_decision": "accepted",
        },
        "task": {
            "task_id": f"task-{case_id}",
            "clause_id": clause_id,
            "domain": "quality",
            "primary_method": method,
            "ai_roles": ["rag_mapping", role],
            "reference": f"GIGW 3.0 {clause_id}",
            "allowed_output_statuses": ["abstain", "partial", "fail"],
            "confidence_ceiling": 0.8,
            "evidence_ids": [f"ev-{case_id}"],
        },
        "expectation": {
            "expected_valid": True,
            "expected_status": expected_status,
            "required_evidence_ids": [f"ev-{case_id}"] if expected_status != "abstain" else [],
            "max_confidence": 0.8,
            "reviewed_by": "reviewer",
        },
    }


def _adapter_report(*, pass_rate: float = 1.0, failed_cases: int = 0) -> dict:
    return {
        "summary": {
            "pass_rate": pass_rate,
            "failed_cases": failed_cases,
            "adapter_error_count": 0,
        },
        "metrics": {
            "error_counts": {},
            "per_clause": {
                "Q09": {
                    "total": 1,
                    "passed": 1 if failed_cases == 0 else 0,
                    "failed": failed_cases,
                    "pass_rate": pass_rate,
                }
            },
        },
    }


def test_ai_layer_readiness_passes_reviewed_traced_adapter_clean_layer() -> None:
    result = evaluate_ai_layer_readiness(
        [_case("q09-partial")],
        _adapter_report(),
        AILayerReadinessPolicy(
            layer_id="nlp_judgement",
            required_methods={"nlp"},
            required_ai_roles={"nlp_judgement"},
            required_clause_ids={"Q09"},
            required_expected_statuses={"partial"},
        ),
    )

    assert result["ready_for_scoring"] is True
    assert result["violations"] == []
    assert result["coverage"]["passed"] is True
    assert result["quality"]["passed"] is True
    assert result["adapter_gate"]["passed"] is True


def test_ai_layer_readiness_blocks_unreviewed_or_unbenchmarked_layer() -> None:
    result = evaluate_ai_layer_readiness(
        [_case("q09-unreviewed", review_status="needs_review")],
        None,
        AILayerReadinessPolicy(
            layer_id="nlp_judgement",
            required_methods={"nlp"},
            required_ai_roles={"nlp_judgement"},
            required_clause_ids={"Q09", "Q10"},
            required_expected_statuses={"partial", "fail"},
        ),
    )

    assert result["ready_for_scoring"] is False
    assert "coverage: missing required clause coverage: Q10" in result["violations"]
    assert "coverage: missing required expected-status coverage: fail" in result["violations"]
    assert "coverage: unreviewed case count 1 exceeds allowed 0" in result["violations"]
    assert any(
        violation.startswith("quality: reviewed_case_ratio")
        for violation in result["violations"]
    )
    assert "adapter_gate: adapter benchmark report is required" in result["violations"]


def test_default_ai_readiness_policies_follow_automation_matrix_methods() -> None:
    policies = build_default_ai_layer_readiness_policies(
        {
            "entries": [
                {"clause_id": "Q09", "primary_method": "nlp"},
                {"clause_id": "Q10", "primary_method": "nlp"},
                {"clause_id": "Q01", "primary_method": "vlm"},
                {"clause_id": "A10", "primary_method": "browser_automation"},
                {"clause_id": "A14", "primary_method": "accessibility_engine"},
                {"clause_id": "L03", "primary_method": "backend_audit"},
            ]
        }
    )

    assert set(policies) == {
        "rag_mapping",
        "nlp_judgement",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    }
    assert policies["nlp_judgement"].required_clause_ids == {"Q09", "Q10"}
    assert policies["nlp_judgement"].required_ai_roles == {"nlp_judgement"}
    assert policies["nlp_judgement"].min_total_cases == 2
    assert policies["vlm_judgement"].required_clause_ids == {"Q01"}
    assert policies["vlm_judgement"].required_methods == {"vlm"}
    assert policies["browser_judgement"].required_clause_ids == {"A10"}
    assert policies["accessibility_mapping"].required_clause_ids == {"A14"}
    assert policies["document_judgement"].required_clause_ids == {"L03"}


def test_runtime_ai_layer_status_separates_tasks_from_scoring_readiness() -> None:
    result = build_runtime_ai_layer_status(
        {
            "tasks": [
                {
                    "task_id": "task-q09",
                    "clause_id": "Q09",
                    "primary_method": "nlp",
                    "ai_roles": ["rag_mapping", "nlp_judgement"],
                    "ready_for_ai": True,
                },
                {
                    "task_id": "task-q01",
                    "clause_id": "Q01",
                    "primary_method": "vlm",
                    "ai_roles": ["rag_mapping", "vlm_judgement"],
                    "ready_for_ai": False,
                },
                {
                    "task_id": "task-a10",
                    "clause_id": "A10",
                    "primary_method": "browser_automation",
                    "ai_roles": ["rag_mapping", "browser_judgement"],
                    "ready_for_ai": True,
                },
            ],
        },
        {
            "accepted_findings": [
                {"metadata": {"ai_task_id": "task-q09"}},
            ],
            "skipped_tasks": [
                {"task_id": "task-q01"},
            ],
        },
        {
            "entries": [
                {"clause_id": "Q09", "primary_method": "nlp"},
                {"clause_id": "Q01", "primary_method": "vlm"},
                {"clause_id": "A10", "primary_method": "browser_automation"},
            ]
        },
    )

    assert result["ready_for_scoring"] is False
    assert result["summary"]["scoring_ready_layer_count"] == 0
    assert set(result["summary"]["blocked_layer_ids"]) == {
        "rag_mapping",
        "nlp_judgement",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    }
    assert result["layers"]["rag_mapping"]["task_count"] == 3
    assert result["layers"]["nlp_judgement"]["accepted_finding_count"] == 1
    assert result["layers"]["vlm_judgement"]["skipped_task_count"] == 1
    assert result["layers"]["browser_judgement"]["task_count"] == 1
    assert "reviewed_benchmark_corpus_not_attached" in result["layers"]["nlp_judgement"][
        "blocking_reasons"
    ]


def test_runtime_ai_layer_status_accepts_attached_benchmark_readiness() -> None:
    result = build_runtime_ai_layer_status(
        {
            "tasks": [
                {
                    "task_id": "task-q09",
                    "clause_id": "Q09",
                    "primary_method": "nlp",
                    "ai_roles": ["rag_mapping", "nlp_judgement"],
                    "ready_for_ai": True,
                },
            ],
        },
        {"accepted_findings": [{"metadata": {"ai_task_id": "task-q09"}}]},
        {
            "entries": [
                {"clause_id": "Q09", "primary_method": "nlp"},
            ]
        },
        benchmark_readiness={
            "layers": {
                "rag_mapping": {"ready_for_scoring": False, "violations": ["rag blocked"]},
                "nlp_judgement": {"ready_for_scoring": True, "violations": []},
                "vlm_judgement": {"ready_for_scoring": False, "violations": ["vlm blocked"]},
                "browser_judgement": {"ready_for_scoring": False, "violations": ["browser blocked"]},
                "accessibility_mapping": {"ready_for_scoring": False, "violations": ["accessibility blocked"]},
                "document_judgement": {"ready_for_scoring": False, "violations": ["document blocked"]},
            }
        },
    )

    assert result["benchmark_readiness_attached"] is True
    assert result["layers"]["nlp_judgement"]["ready_for_scoring"] is True
    assert result["layers"]["nlp_judgement"]["runtime_status"] == "benchmark_ready"
    assert result["layers"]["nlp_judgement"]["blocking_reasons"] == []
    assert result["summary"]["scoring_ready_layer_count"] == 1
    assert result["summary"]["blocked_layer_ids"] == [
        "rag_mapping",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    ]


def test_ai_layer_readiness_can_be_loaded_from_artifact_files(tmp_path) -> None:
    benchmark_file = tmp_path / "reviewed_benchmark.json"
    adapter_report = tmp_path / "adapter_report.json"
    benchmark_file.write_text(
        json.dumps(
            {
                "cases": [
                    _case("q09-abstain", expected_status="abstain"),
                    _case("q09-partial", expected_status="partial"),
                    _case("q09-fail", expected_status="fail"),
                ]
            }
        ),
        encoding="utf-8",
    )
    adapter_report.write_text(
        json.dumps(_adapter_report()),
        encoding="utf-8",
    )

    result = evaluate_default_ai_layer_readiness_from_files(
        benchmark_file,
        adapter_report_path=adapter_report,
        matrix={"entries": [{"clause_id": "Q09", "primary_method": "nlp"}]},
    )

    assert result["layers"]["nlp_judgement"]["ready_for_scoring"] is True
    assert result["layers"]["nlp_judgement"]["violations"] == []
    assert "rag_mapping" in result["summary"]["blocked_layer_ids"]


def _settings_with_readiness_report(path: Path) -> AppSettings:
    return AppSettings(
        project_root=path.parent,
        data_dir=path.parent,
        audit_db_path=path.parent / "audit.sqlite3",
        artifact_root=path.parent / "artifacts",
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="none",
        ai_endpoint_url=None,
        ai_model_name=None,
        ai_timeout_seconds=1.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
        ai_layer_readiness_report_path=path,
    )


def test_configured_readiness_can_load_consolidated_layer_report(tmp_path) -> None:
    report_path = tmp_path / "model_layer_readiness_summary.json"
    report_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "ready_for_full_ai_scoring": False,
                "layers": {
                    "nlp_judgement": {"ready_for_scoring": True, "violations": []},
                    "vlm_judgement": {
                        "ready_for_scoring": False,
                        "violations": ["vlm blocked"],
                    },
                },
                "summary": {
                    "layer_count": 2,
                    "ready_layer_count": 1,
                    "blocked_layer_ids": ["vlm_judgement"],
                },
            }
        ),
        encoding="utf-8",
    )

    result = load_configured_ai_layer_readiness(
        _settings_with_readiness_report(report_path)
    )

    assert result["layers"]["nlp_judgement"]["ready_for_scoring"] is True
    assert result["summary"]["blocked_layer_ids"] == ["vlm_judgement"]
    assert result["ready_for_scoring"] is False


def test_configured_readiness_loads_default_local_summary_when_present(tmp_path) -> None:
    report_path = tmp_path / "benchmarks" / "model_layer_readiness_summary.json"
    report_path.parent.mkdir()
    report_path.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "ready_for_full_ai_scoring": False,
                "layers": {
                    "rag_mapping": {"ready_for_scoring": True, "violations": []},
                    "vlm_judgement": {
                        "ready_for_scoring": False,
                        "violations": ["vlm blocked"],
                    },
                },
                "summary": {
                    "layer_count": 2,
                    "ready_layer_count": 1,
                    "blocked_layer_ids": ["vlm_judgement"],
                },
            }
        ),
        encoding="utf-8",
    )
    settings = AppSettings(
        project_root=tmp_path,
        data_dir=tmp_path,
        audit_db_path=tmp_path / "audit.sqlite3",
        artifact_root=tmp_path / "artifacts",
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="local_engine",
        ai_endpoint_url=None,
        ai_model_name=None,
        ai_timeout_seconds=1.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )

    result = load_configured_ai_layer_readiness(settings)

    assert result["source"] == "default_local_model_layer_readiness_report"
    assert result["source_path"] == str(report_path)
    assert result["layers"]["rag_mapping"]["ready_for_scoring"] is True
    assert result["summary"]["blocked_layer_ids"] == ["vlm_judgement"]


def test_configured_readiness_fails_closed_for_bad_layer_report(tmp_path) -> None:
    report_path = tmp_path / "bad_layers.json"
    report_path.write_text(json.dumps({"schema_version": "1.0"}), encoding="utf-8")

    result = load_configured_ai_layer_readiness(
        _settings_with_readiness_report(report_path)
    )

    assert result["ready_for_scoring"] is False
    assert "layers object" in result["load_error"]
    assert "vlm_judgement" in result["summary"]["blocked_layer_ids"]
