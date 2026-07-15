from __future__ import annotations

import json

from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_contract import validate_benchmark_contract
from app.ai.benchmark_coverage import BenchmarkCoverageConfig, evaluate_benchmark_coverage
from app.ai.benchmark_quality import BenchmarkQualityConfig, evaluate_benchmark_quality
from app.ai.local_benchmark_fixtures import build_local_nlp_benchmark_payload
from app.ai.local_nlp import CLAUSE_PROFILES
from scripts.run_local_ai_benchmarks import run


def test_local_ai_benchmark_fixture_is_reviewed_and_contract_valid() -> None:
    payload = build_local_nlp_benchmark_payload()
    cases = payload["cases"]

    assert payload["case_count"] == len(cases)
    assert len(cases) == len(CLAUSE_PROFILES) + 6
    assert all(case["review_status"] == "reviewed" for case in cases)

    contract = validate_benchmark_contract(cases)
    assert contract["valid"] is True

    coverage = evaluate_benchmark_coverage(
        cases,
        BenchmarkCoverageConfig(
            min_total_cases=len(CLAUSE_PROFILES),
            required_clause_ids=set(CLAUSE_PROFILES),
            required_methods={"nlp"},
            required_ai_roles={"rag_mapping", "nlp_judgement"},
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


def test_run_local_ai_benchmarks_writes_repeatable_reports(tmp_path) -> None:
    summary = run(tmp_path)

    assert summary["case_count"] == len(CLAUSE_PROFILES) + 6
    assert load_benchmark_cases(
        summary["benchmark_file"],
        require_reviewed=True,
        require_candidate=False,
    )
    for path in [summary["reports"]["local_nlp"], summary["reports"]["local_rag"]]:
        report = json.loads(open(path, encoding="utf-8").read())
        assert report["schema_version"] == "1.0"
        assert report["passed"] is True
    for path in [
        summary["reports"]["local_nlp_adapter"],
        summary["reports"]["local_rag_adapter"],
    ]:
        report = json.loads(open(path, encoding="utf-8").read())
        assert report["schema_version"] == "1.0"
        assert report["summary"]["pass_rate"] == 1.0

    readiness = json.loads(
        open(summary["reports"]["default_layer_readiness"], encoding="utf-8").read()
    )
    assert readiness["schema_version"] == "1.0"
    assert readiness["summary"]["ready_layer_count"] == 2
    assert "nlp_judgement" not in readiness["summary"]["blocked_layer_ids"]
    assert "rag_mapping" not in readiness["summary"]["blocked_layer_ids"]

    assert summary["results"]["local_nlp"]["adapter_gate_passed"] is True
    assert summary["results"]["local_rag"]["adapter_gate_passed"] is True
    assert summary["results"]["default_layer_readiness"]["ready_layer_count"] == 2
    assert summary["results"]["local_nlp"]["benchmark_pass_rate"] == 1.0
    assert summary["results"]["local_rag"]["benchmark_pass_rate"] == 1.0
