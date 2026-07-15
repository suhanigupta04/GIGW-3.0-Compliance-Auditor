from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.ai.adapters import AIAdapter
from app.ai.benchmark_coverage import BenchmarkCoverageConfig
from app.ai.benchmark_gate import BenchmarkGateConfig
from app.ai.benchmark_quality import BenchmarkQualityConfig
from app.ai.provenance import stable_json_hash


def _adapter_id(adapter: AIAdapter) -> str:
    return str(getattr(adapter, "adapter_id", adapter.__class__.__name__))


def _coverage_config_dict(config: BenchmarkCoverageConfig | None) -> dict[str, Any]:
    config = config or BenchmarkCoverageConfig()
    return {
        "min_total_cases": config.min_total_cases,
        "required_clause_ids": sorted(config.required_clause_ids),
        "required_domains": sorted(config.required_domains),
        "required_methods": sorted(config.required_methods),
        "required_ai_roles": sorted(config.required_ai_roles),
        "required_expected_statuses": sorted(config.required_expected_statuses),
        "min_cases_per_clause": config.min_cases_per_clause,
        "require_all_reviewed": config.require_all_reviewed,
    }


def _gate_config_dict(config: BenchmarkGateConfig | None) -> dict[str, Any]:
    config = config or BenchmarkGateConfig()
    return {
        "min_pass_rate": config.min_pass_rate,
        "max_failed_cases": config.max_failed_cases,
        "max_adapter_errors": config.max_adapter_errors,
        "max_validation_errors": config.max_validation_errors,
        "max_evidence_citation_errors": config.max_evidence_citation_errors,
        "max_status_errors": config.max_status_errors,
        "min_per_clause_pass_rate": config.min_per_clause_pass_rate,
    }


def _quality_config_dict(config: BenchmarkQualityConfig | None) -> dict[str, Any]:
    config = config or BenchmarkQualityConfig()
    return {
        "require_case_source": config.require_case_source,
        "require_task_hash": config.require_task_hash,
        "require_expected_reviewer": config.require_expected_reviewer,
        "allowed_source_types": sorted(config.allowed_source_types),
        "min_reviewed_case_ratio": config.min_reviewed_case_ratio,
    }


def build_benchmark_suite_provenance(
    *,
    cases: list[dict[str, Any]],
    adapter: AIAdapter,
    coverage_config: BenchmarkCoverageConfig | None,
    gate_config: BenchmarkGateConfig | None,
    quality_config: BenchmarkQualityConfig | None = None,
) -> dict[str, Any]:
    """Build reproducible provenance for a complete AI benchmark suite run."""

    coverage = _coverage_config_dict(coverage_config)
    gate = _gate_config_dict(gate_config)
    quality = _quality_config_dict(quality_config)
    case_ids = [str(case.get("case_id") or "") for case in cases]
    return {
        "schema_version": "1.0",
        "recorded_at": datetime.now(UTC).isoformat(),
        "adapter_id": _adapter_id(adapter),
        "case_count": len(cases),
        "case_ids": case_ids,
        "benchmark_cases_hash": stable_json_hash(cases),
        "coverage_config_hash": stable_json_hash(coverage),
        "gate_config_hash": stable_json_hash(gate),
        "quality_config_hash": stable_json_hash(quality),
        "suite_config_hash": stable_json_hash(
            {
                "coverage": coverage,
                "gate": gate,
                "quality": quality,
                "adapter_id": _adapter_id(adapter),
            }
        ),
    }
