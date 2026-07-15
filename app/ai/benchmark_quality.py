from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BenchmarkQualityConfig:
    """Provenance and review-quality expectations for AI benchmark corpora."""

    require_case_source: bool = False
    require_task_hash: bool = False
    require_expected_reviewer: bool = False
    allowed_source_types: set[str] = field(default_factory=set)
    min_reviewed_case_ratio: float = 0.0


def _source(case: dict[str, Any]) -> dict[str, Any]:
    source = case.get("source")
    return source if isinstance(source, dict) else {}


def _expectation(case: dict[str, Any]) -> dict[str, Any]:
    expectation = case.get("expectation")
    return expectation if isinstance(expectation, dict) else {}


def _review(case: dict[str, Any]) -> dict[str, Any]:
    review = case.get("review")
    return review if isinstance(review, dict) else {}


def _source_type(case: dict[str, Any]) -> str:
    source = _source(case)
    return str(
        source.get("case_source_type")
        or source.get("source_type")
        or source.get("type")
        or "unspecified"
    ).strip().lower()


def _reviewer(case: dict[str, Any]) -> str:
    expectation = _expectation(case)
    review = _review(case)
    return str(
        expectation.get("reviewed_by")
        or review.get("reviewed_by")
        or review.get("reviewer")
        or ""
    ).strip()


def _has_task_hash(case: dict[str, Any]) -> bool:
    source = _source(case)
    return bool(
        source.get("task_hash")
        or source.get("task_packet_hash")
        or source.get("task_plan_hash")
        or source.get("benchmark_cases_hash")
    )


def analyze_benchmark_quality(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize benchmark corpus provenance and human-review metadata."""

    source_type_counts: Counter[str] = Counter()
    review_status_counts: Counter[str] = Counter()
    missing_source_case_ids: list[str] = []
    missing_task_hash_case_ids: list[str] = []
    missing_reviewer_case_ids: list[str] = []

    for case in cases:
        case_id = str(case.get("case_id") or "")
        source = _source(case)
        source_type = _source_type(case)
        source_type_counts[source_type] += 1
        review_status = str(case.get("review_status") or "unknown").strip().lower()
        review_status_counts[review_status] += 1

        if not source:
            missing_source_case_ids.append(case_id)
        if not _has_task_hash(case):
            missing_task_hash_case_ids.append(case_id)
        if not _reviewer(case):
            missing_reviewer_case_ids.append(case_id)

    total_cases = len(cases)
    reviewed_count = int(review_status_counts.get("reviewed") or 0)
    return {
        "total_cases": total_cases,
        "reviewed_case_count": reviewed_count,
        "reviewed_case_ratio": round(reviewed_count / total_cases, 4) if total_cases else 0.0,
        "source_type_counts": dict(sorted(source_type_counts.items())),
        "review_status_counts": dict(sorted(review_status_counts.items())),
        "missing_source_case_ids": sorted(case_id for case_id in missing_source_case_ids if case_id),
        "missing_task_hash_case_ids": sorted(case_id for case_id in missing_task_hash_case_ids if case_id),
        "missing_reviewer_case_ids": sorted(case_id for case_id in missing_reviewer_case_ids if case_id),
    }


def evaluate_benchmark_quality(
    cases: list[dict[str, Any]],
    config: BenchmarkQualityConfig | None = None,
) -> dict[str, Any]:
    """Evaluate benchmark corpus provenance against quality expectations."""

    config = config or BenchmarkQualityConfig()
    quality = analyze_benchmark_quality(cases)
    violations: list[str] = []

    if quality["reviewed_case_ratio"] < config.min_reviewed_case_ratio:
        violations.append(
            f"reviewed_case_ratio {quality['reviewed_case_ratio']:.4f} below required "
            f"{config.min_reviewed_case_ratio:.4f}"
        )

    if config.require_case_source and quality["missing_source_case_ids"]:
        violations.append(
            "cases missing source metadata: "
            + ", ".join(quality["missing_source_case_ids"])
        )

    if config.require_task_hash and quality["missing_task_hash_case_ids"]:
        violations.append(
            "cases missing task/source hash metadata: "
            + ", ".join(quality["missing_task_hash_case_ids"])
        )

    if config.require_expected_reviewer and quality["missing_reviewer_case_ids"]:
        violations.append(
            "cases missing expected-output reviewer metadata: "
            + ", ".join(quality["missing_reviewer_case_ids"])
        )

    if config.allowed_source_types:
        unknown_types = sorted(set(quality["source_type_counts"]) - config.allowed_source_types)
        if unknown_types:
            violations.append(
                "benchmark source types outside allowed set: " + ", ".join(unknown_types)
            )

    return {
        "passed": not violations,
        "violations": violations,
        "quality": quality,
        "config": {
            "require_case_source": config.require_case_source,
            "require_task_hash": config.require_task_hash,
            "require_expected_reviewer": config.require_expected_reviewer,
            "allowed_source_types": sorted(config.allowed_source_types),
            "min_reviewed_case_ratio": config.min_reviewed_case_ratio,
        },
    }
