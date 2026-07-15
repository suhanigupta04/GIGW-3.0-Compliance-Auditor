from __future__ import annotations

import json

from app.ai.accessibility_benchmark_fixtures import (
    ACCESSIBILITY_MAPPING_CLAUSE_IDS,
    build_local_accessibility_benchmark_payload,
)
from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_contract import validate_benchmark_contract
from app.ai.benchmark_coverage import BenchmarkCoverageConfig, evaluate_benchmark_coverage
from app.ai.benchmark_quality import BenchmarkQualityConfig, evaluate_benchmark_quality
from scripts.run_local_accessibility_benchmarks import run


def test_local_accessibility_benchmark_fixture_is_reviewed_and_contract_valid() -> None:
    payload = build_local_accessibility_benchmark_payload()
    cases = payload["cases"]

    assert payload["case_count"] == len(ACCESSIBILITY_MAPPING_CLAUSE_IDS) + 2
    assert all(case["review_status"] == "reviewed" for case in cases)
    assert {
        case["expectation"]["expected_status"] for case in cases
    } == {"abstain", "fail", "partial"}

    contract = validate_benchmark_contract(cases)
    assert contract["valid"] is True

    coverage = evaluate_benchmark_coverage(
        cases,
        BenchmarkCoverageConfig(
            min_total_cases=len(ACCESSIBILITY_MAPPING_CLAUSE_IDS),
            required_clause_ids=set(ACCESSIBILITY_MAPPING_CLAUSE_IDS),
            required_methods={"accessibility_engine"},
            required_ai_roles={"accessibility_mapping"},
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


def test_run_local_accessibility_benchmarks_writes_readiness_report(tmp_path) -> None:
    summary = run(tmp_path)

    assert summary["case_count"] == len(ACCESSIBILITY_MAPPING_CLAUSE_IDS) + 2
    assert load_benchmark_cases(
        summary["benchmark_file"],
        require_reviewed=True,
        require_candidate=False,
    )
    assert summary["results"]["suite"]["adapter_gate_passed"] is True
    assert summary["results"]["suite"]["benchmark_pass_rate"] == 1.0
    assert summary["results"]["accessibility_ready_for_scoring"] is True
    assert summary["results"]["accessibility_readiness_violations"] == []

    readiness = json.loads(
        open(summary["reports"]["accessibility_readiness"], encoding="utf-8").read()
    )
    assert readiness["layer_id"] == "accessibility_mapping"
    assert readiness["ready_for_scoring"] is True
