from __future__ import annotations

from typing import Any

from app.ai.adapters import AIAdapter
from app.ai.benchmark_contract import validate_benchmark_contract
from app.ai.benchmark_coverage import (
    BenchmarkCoverageConfig,
    evaluate_benchmark_coverage,
)
from app.ai.benchmark_gate import BenchmarkGateConfig, evaluate_benchmark_gate
from app.ai.benchmark_provenance import build_benchmark_suite_provenance
from app.ai.benchmark_quality import BenchmarkQualityConfig, evaluate_benchmark_quality
from app.ai.benchmark_runner import run_adapter_benchmark


def run_benchmark_suite(
    cases: list[dict[str, Any]],
    adapter: AIAdapter,
    *,
    coverage_config: BenchmarkCoverageConfig | None = None,
    gate_config: BenchmarkGateConfig | None = None,
    quality_config: BenchmarkQualityConfig | None = None,
) -> dict[str, Any]:
    """Run contract, coverage, adapter, and gate checks as one benchmark suite."""

    provenance = build_benchmark_suite_provenance(
        cases=cases,
        adapter=adapter,
        coverage_config=coverage_config,
        gate_config=gate_config,
        quality_config=quality_config,
    )
    contract = validate_benchmark_contract(cases)
    coverage = evaluate_benchmark_coverage(cases, coverage_config)
    quality = evaluate_benchmark_quality(cases, quality_config)
    adapter_report = run_adapter_benchmark(cases, adapter)
    gate = evaluate_benchmark_gate(adapter_report, gate_config)
    adapter_report["gate"] = gate.to_dict()

    passed = bool(contract["valid"] and coverage["passed"] and quality["passed"] and gate.passed)
    return {
        "schema_version": "1.0",
        "passed": passed,
        "provenance": provenance,
        "contract": contract,
        "coverage": coverage,
        "quality": quality,
        "adapter_benchmark": adapter_report,
        "summary": {
            "contract_valid": contract["valid"],
            "coverage_passed": coverage["passed"],
            "quality_passed": quality["passed"],
            "adapter_gate_passed": gate.passed,
            "benchmark_pass_rate": adapter_report["summary"]["pass_rate"],
            "adapter_error_count": adapter_report["summary"].get("adapter_error_count", 0),
            "total_cases": adapter_report["summary"].get("total_cases", len(cases)),
            "failed_case_ids": adapter_report["summary"]["failed_case_ids"],
        },
    }
