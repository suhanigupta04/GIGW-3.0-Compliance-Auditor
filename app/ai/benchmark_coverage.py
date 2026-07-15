from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BenchmarkCoverageConfig:
    """Minimum benchmark corpus coverage expectations."""

    min_total_cases: int = 1
    required_clause_ids: set[str] = field(default_factory=set)
    required_domains: set[str] = field(default_factory=set)
    required_methods: set[str] = field(default_factory=set)
    required_ai_roles: set[str] = field(default_factory=set)
    required_expected_statuses: set[str] = field(default_factory=set)
    min_cases_per_clause: int | None = None
    require_all_reviewed: bool = True


def _task(case: dict[str, Any]) -> dict[str, Any]:
    task = case.get("task")
    return task if isinstance(task, dict) else {}


def _expectation(case: dict[str, Any]) -> dict[str, Any]:
    expectation = case.get("expectation")
    return expectation if isinstance(expectation, dict) else {}


def _case_status(case: dict[str, Any]) -> str:
    return str(case.get("review_status") or "unknown").strip().lower()


def analyze_benchmark_coverage(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize what a benchmark corpus actually covers."""

    clause_counts: Counter[str] = Counter()
    domain_counts: Counter[str] = Counter()
    method_counts: Counter[str] = Counter()
    role_counts: Counter[str] = Counter()
    expected_status_counts: Counter[str] = Counter()
    review_status_counts: Counter[str] = Counter()
    cases_by_clause: dict[str, list[str]] = {}

    for case in cases:
        task = _task(case)
        expectation = _expectation(case)
        case_id = str(case.get("case_id") or "")
        clause_id = str(task.get("clause_id") or "unknown")
        domain = str(task.get("domain") or "unknown")
        method = str(task.get("primary_method") or "unknown")
        expected_status = str(expectation.get("expected_status") or "unknown")

        clause_counts[clause_id] += 1
        domain_counts[domain] += 1
        method_counts[method] += 1
        expected_status_counts[expected_status] += 1
        review_status_counts[_case_status(case)] += 1
        cases_by_clause.setdefault(clause_id, []).append(case_id)
        for role in task.get("ai_roles") or []:
            role_counts[str(role)] += 1

    return {
        "total_cases": len(cases),
        "clause_counts": dict(sorted(clause_counts.items())),
        "domain_counts": dict(sorted(domain_counts.items())),
        "method_counts": dict(sorted(method_counts.items())),
        "ai_role_counts": dict(sorted(role_counts.items())),
        "expected_status_counts": dict(sorted(expected_status_counts.items())),
        "review_status_counts": dict(sorted(review_status_counts.items())),
        "cases_by_clause": {
            clause_id: sorted(case_ids)
            for clause_id, case_ids in sorted(cases_by_clause.items())
        },
    }


def evaluate_benchmark_coverage(
    cases: list[dict[str, Any]],
    config: BenchmarkCoverageConfig | None = None,
) -> dict[str, Any]:
    """Evaluate a benchmark corpus against minimum coverage expectations."""

    config = config or BenchmarkCoverageConfig()
    coverage = analyze_benchmark_coverage(cases)
    violations: list[str] = []

    total_cases = int(coverage["total_cases"])
    if total_cases < config.min_total_cases:
        violations.append(
            f"total_cases {total_cases} below required {config.min_total_cases}"
        )

    clause_counts = coverage["clause_counts"]
    missing_clauses = sorted(config.required_clause_ids - set(clause_counts))
    if missing_clauses:
        violations.append("missing required clause coverage: " + ", ".join(missing_clauses))

    for clause_id in sorted(config.required_clause_ids):
        if config.min_cases_per_clause is None:
            continue
        count = int(clause_counts.get(clause_id) or 0)
        if count < config.min_cases_per_clause:
            violations.append(
                f"{clause_id} case count {count} below required "
                f"{config.min_cases_per_clause}"
            )

    missing_domains = sorted(config.required_domains - set(coverage["domain_counts"]))
    if missing_domains:
        violations.append("missing required domain coverage: " + ", ".join(missing_domains))

    missing_methods = sorted(config.required_methods - set(coverage["method_counts"]))
    if missing_methods:
        violations.append("missing required method coverage: " + ", ".join(missing_methods))

    missing_roles = sorted(config.required_ai_roles - set(coverage["ai_role_counts"]))
    if missing_roles:
        violations.append("missing required AI role coverage: " + ", ".join(missing_roles))

    missing_statuses = sorted(
        config.required_expected_statuses - set(coverage["expected_status_counts"])
    )
    if missing_statuses:
        violations.append(
            "missing required expected-status coverage: " + ", ".join(missing_statuses)
        )

    if config.require_all_reviewed:
        unreviewed_count = total_cases - int(coverage["review_status_counts"].get("reviewed") or 0)
        if unreviewed_count:
            violations.append(f"unreviewed case count {unreviewed_count} exceeds allowed 0")

    return {
        "passed": not violations,
        "violations": violations,
        "coverage": coverage,
        "config": {
            "min_total_cases": config.min_total_cases,
            "required_clause_ids": sorted(config.required_clause_ids),
            "required_domains": sorted(config.required_domains),
            "required_methods": sorted(config.required_methods),
            "required_ai_roles": sorted(config.required_ai_roles),
            "required_expected_statuses": sorted(config.required_expected_statuses),
            "min_cases_per_clause": config.min_cases_per_clause,
            "require_all_reviewed": config.require_all_reviewed,
        },
    }
