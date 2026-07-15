from __future__ import annotations

from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.benchmark_coverage import BenchmarkCoverageConfig
from app.ai.benchmark_gate import BenchmarkGateConfig
from app.ai.benchmark_provenance import build_benchmark_suite_provenance


def _case() -> dict:
    return {
        "case_id": "case-q09",
        "task": {
            "task_id": "ai:Q09:homepage",
            "clause_id": "Q09",
            "reference": "GIGW 3.0 Quality Guideline 9",
            "allowed_output_statuses": ["partial", "abstain"],
            "confidence_ceiling": 0.55,
            "evidence_ids": ["ev:title"],
        },
        "expectation": {"expected_status": "partial"},
    }


def test_benchmark_suite_provenance_hashes_inputs_and_configs() -> None:
    adapter = StaticCandidateAIAdapter(candidates_by_task_id={})
    provenance = build_benchmark_suite_provenance(
        cases=[_case()],
        adapter=adapter,
        coverage_config=BenchmarkCoverageConfig(required_clause_ids={"Q09"}),
        gate_config=BenchmarkGateConfig(min_pass_rate=0.9),
    )

    assert provenance["schema_version"] == "1.0"
    assert provenance["adapter_id"] == "static/test_candidates"
    assert provenance["case_count"] == 1
    assert provenance["case_ids"] == ["case-q09"]
    assert len(provenance["benchmark_cases_hash"]) == 64
    assert len(provenance["coverage_config_hash"]) == 64
    assert len(provenance["gate_config_hash"]) == 64
    assert len(provenance["suite_config_hash"]) == 64


def test_benchmark_suite_provenance_is_stable_except_timestamp() -> None:
    adapter = StaticCandidateAIAdapter(candidates_by_task_id={})
    first = build_benchmark_suite_provenance(
        cases=[_case()],
        adapter=adapter,
        coverage_config=BenchmarkCoverageConfig(required_clause_ids={"Q09"}),
        gate_config=BenchmarkGateConfig(min_pass_rate=0.9),
    )
    second = build_benchmark_suite_provenance(
        cases=[_case()],
        adapter=adapter,
        coverage_config=BenchmarkCoverageConfig(required_clause_ids={"Q09"}),
        gate_config=BenchmarkGateConfig(min_pass_rate=0.9),
    )

    first.pop("recorded_at")
    second.pop("recorded_at")

    assert first == second
