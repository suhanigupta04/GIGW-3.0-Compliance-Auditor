from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BenchmarkGateConfig:
    """Acceptance thresholds for AI adapter benchmark reports."""

    min_pass_rate: float = 1.0
    max_failed_cases: int = 0
    max_adapter_errors: int = 0
    max_validation_errors: int = 0
    max_evidence_citation_errors: int = 0
    max_status_errors: int | None = None
    min_per_clause_pass_rate: float | None = None


@dataclass(frozen=True)
class BenchmarkGateResult:
    passed: bool
    violations: list[str] = field(default_factory=list)
    config: BenchmarkGateConfig = field(default_factory=BenchmarkGateConfig)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "violations": self.violations,
            "config": {
                "min_pass_rate": self.config.min_pass_rate,
                "max_failed_cases": self.config.max_failed_cases,
                "max_adapter_errors": self.config.max_adapter_errors,
                "max_validation_errors": self.config.max_validation_errors,
                "max_evidence_citation_errors": self.config.max_evidence_citation_errors,
                "max_status_errors": self.config.max_status_errors,
                "min_per_clause_pass_rate": self.config.min_per_clause_pass_rate,
            },
        }


def _error_count(report: dict[str, Any], key: str) -> int:
    metrics = report.get("metrics") or {}
    error_counts = metrics.get("error_counts") or {}
    return int(error_counts.get(key) or 0)


def evaluate_benchmark_gate(
    report: dict[str, Any],
    config: BenchmarkGateConfig | None = None,
) -> BenchmarkGateResult:
    """Evaluate whether an AI benchmark report satisfies acceptance thresholds."""

    config = config or BenchmarkGateConfig()
    summary = report.get("summary") or {}
    metrics = report.get("metrics") or {}
    violations: list[str] = []

    pass_rate = float(summary.get("pass_rate") or 0.0)
    if pass_rate < config.min_pass_rate:
        violations.append(
            f"pass_rate {pass_rate:.4f} below required {config.min_pass_rate:.4f}"
        )

    failed_cases = int(summary.get("failed_cases") or 0)
    if failed_cases > config.max_failed_cases:
        violations.append(
            f"failed_cases {failed_cases} exceeds allowed {config.max_failed_cases}"
        )

    adapter_errors = int(summary.get("adapter_error_count") or 0)
    if adapter_errors > config.max_adapter_errors:
        violations.append(
            f"adapter_error_count {adapter_errors} exceeds allowed {config.max_adapter_errors}"
        )

    validation_errors = _error_count(report, "validation_error")
    if validation_errors > config.max_validation_errors:
        violations.append(
            f"validation_error count {validation_errors} exceeds allowed "
            f"{config.max_validation_errors}"
        )

    evidence_errors = _error_count(report, "evidence_citation_error")
    if evidence_errors > config.max_evidence_citation_errors:
        violations.append(
            f"evidence_citation_error count {evidence_errors} exceeds allowed "
            f"{config.max_evidence_citation_errors}"
        )

    if config.max_status_errors is not None:
        status_errors = _error_count(report, "status_error")
        if status_errors > config.max_status_errors:
            violations.append(
                f"status_error count {status_errors} exceeds allowed "
                f"{config.max_status_errors}"
            )

    if config.min_per_clause_pass_rate is not None:
        per_clause = metrics.get("per_clause") or {}
        for clause_id, clause_metrics in sorted(per_clause.items()):
            clause_pass_rate = float(clause_metrics.get("pass_rate") or 0.0)
            if clause_pass_rate < config.min_per_clause_pass_rate:
                violations.append(
                    f"{clause_id} pass_rate {clause_pass_rate:.4f} below required "
                    f"{config.min_per_clause_pass_rate:.4f}"
                )

    return BenchmarkGateResult(
        passed=not violations,
        violations=violations,
        config=config,
    )
