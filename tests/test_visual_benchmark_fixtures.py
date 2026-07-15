from __future__ import annotations

import json

from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_contract import validate_benchmark_contract
from app.ai.benchmark_coverage import BenchmarkCoverageConfig, evaluate_benchmark_coverage
from app.ai.benchmark_quality import BenchmarkQualityConfig, evaluate_benchmark_quality
from app.ai.visual_benchmark_fixtures import (
    VLM_BENCHMARK_CLAUSE_IDS,
    build_local_vlm_benchmark_payload,
)
from scripts.build_local_vlm_benchmark import run


def test_local_vlm_benchmark_payload_is_reviewed_and_visual_contract_valid(tmp_path) -> None:
    payload = build_local_vlm_benchmark_payload(tmp_path / "visual_assets")
    cases = payload["cases"]

    assert payload["case_count"] == len(VLM_BENCHMARK_CLAUSE_IDS) + 2
    assert all(case["review_status"] == "reviewed" for case in cases)
    assert all(case["task"]["primary_method"] == "vlm" for case in cases)
    assert all("vlm_judgement" in case["task"]["ai_roles"] for case in cases)
    assert all(case["task"]["visual_inputs"] for case in cases)
    assert {
        case["expectation"]["expected_status"] for case in cases
    } == {"abstain", "fail", "partial"}

    contract = validate_benchmark_contract(cases)
    assert contract["valid"] is True

    coverage = evaluate_benchmark_coverage(
        cases,
        BenchmarkCoverageConfig(
            min_total_cases=len(VLM_BENCHMARK_CLAUSE_IDS),
            required_clause_ids=set(VLM_BENCHMARK_CLAUSE_IDS),
            required_methods={"vlm"},
            required_ai_roles={"vlm_judgement"},
            required_expected_statuses={"abstain", "fail", "partial"},
            min_cases_per_clause=1,
            require_all_reviewed=True,
        ),
    )
    assert coverage["passed"] is True

    quality = evaluate_benchmark_quality(
        cases,
        BenchmarkQualityConfig(
            require_case_source=True,
            require_task_hash=True,
            require_expected_reviewer=True,
            allowed_source_types={"reviewed_regression_fixture"},
            min_reviewed_case_ratio=1.0,
        ),
    )
    assert quality["passed"] is True


def test_build_local_vlm_benchmark_script_writes_contract_valid_assets(tmp_path) -> None:
    summary = run(tmp_path)

    assert summary["case_count"] == len(VLM_BENCHMARK_CLAUSE_IDS) + 2
    assert summary["contract_valid"] is True
    cases = load_benchmark_cases(
        summary["benchmark_file"],
        require_reviewed=True,
        require_candidate=True,
    )
    assert len(cases) == len(VLM_BENCHMARK_CLAUSE_IDS) + 2
    for case in cases:
        screenshot_path = case["task"]["visual_inputs"][0]["screenshot_path"]
        assert screenshot_path.endswith(".png")

    stored_summary = json.loads((tmp_path / "local_vlm_benchmark_summary.json").read_text())
    assert stored_summary["benchmark_file"] == summary["benchmark_file"]
