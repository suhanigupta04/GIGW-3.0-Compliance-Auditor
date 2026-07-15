from __future__ import annotations

from app.ai.benchmark_gate import BenchmarkGateConfig, evaluate_benchmark_gate


def _report(**summary_overrides: object) -> dict:
    summary = {
        "pass_rate": 1.0,
        "failed_cases": 0,
        "adapter_error_count": 0,
    }
    summary.update(summary_overrides)
    return {
        "summary": summary,
        "metrics": {
            "error_counts": {},
            "per_clause": {
                "Q09": {
                    "total": 1,
                    "passed": 1,
                    "failed": 0,
                    "pass_rate": 1.0,
                }
            },
        },
    }


def test_benchmark_gate_passes_clean_report() -> None:
    result = evaluate_benchmark_gate(_report())

    assert result.passed
    assert result.violations == []
    assert result.to_dict()["config"]["min_pass_rate"] == 1.0


def test_benchmark_gate_rejects_low_pass_rate_and_failed_cases() -> None:
    result = evaluate_benchmark_gate(_report(pass_rate=0.75, failed_cases=2))

    assert not result.passed
    assert "pass_rate 0.7500 below required 1.0000" in result.violations
    assert "failed_cases 2 exceeds allowed 0" in result.violations


def test_benchmark_gate_rejects_error_taxonomy_thresholds() -> None:
    report = _report()
    report["metrics"]["error_counts"] = {
        "validation_error": 1,
        "evidence_citation_error": 2,
        "status_error": 3,
    }

    result = evaluate_benchmark_gate(
        report,
        BenchmarkGateConfig(
            max_validation_errors=0,
            max_evidence_citation_errors=1,
            max_status_errors=2,
        ),
    )

    assert not result.passed
    assert "validation_error count 1 exceeds allowed 0" in result.violations
    assert "evidence_citation_error count 2 exceeds allowed 1" in result.violations
    assert "status_error count 3 exceeds allowed 2" in result.violations


def test_benchmark_gate_rejects_low_per_clause_rate() -> None:
    report = _report()
    report["metrics"]["per_clause"]["Q10"] = {
        "total": 2,
        "passed": 1,
        "failed": 1,
        "pass_rate": 0.5,
    }

    result = evaluate_benchmark_gate(
        report,
        BenchmarkGateConfig(min_per_clause_pass_rate=0.8),
    )

    assert not result.passed
    assert "Q10 pass_rate 0.5000 below required 0.8000" in result.violations


def test_benchmark_gate_rejects_adapter_errors() -> None:
    result = evaluate_benchmark_gate(_report(adapter_error_count=1))

    assert not result.passed
    assert "adapter_error_count 1 exceeds allowed 0" in result.violations
