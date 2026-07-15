from __future__ import annotations

from app.ai.benchmark_quality import (
    BenchmarkQualityConfig,
    analyze_benchmark_quality,
    evaluate_benchmark_quality,
)


def _case(
    case_id: str,
    *,
    review_status: str = "reviewed",
    source: dict | None = None,
    expectation: dict | None = None,
) -> dict:
    return {
        "case_id": case_id,
        "review_status": review_status,
        "source": source or {},
        "expectation": expectation or {},
        "task": {"clause_id": "Q09"},
    }


def test_analyze_benchmark_quality_counts_source_and_review_metadata() -> None:
    quality = analyze_benchmark_quality(
        [
            _case(
                "case-real",
                source={
                    "case_source_type": "real_public_site",
                    "task_packet_hash": "hash-1",
                },
                expectation={"reviewed_by": "human-reviewer"},
            ),
            _case("case-seed", review_status="needs_review"),
        ]
    )

    assert quality["total_cases"] == 2
    assert quality["reviewed_case_count"] == 1
    assert quality["reviewed_case_ratio"] == 0.5
    assert quality["source_type_counts"] == {
        "real_public_site": 1,
        "unspecified": 1,
    }
    assert quality["missing_source_case_ids"] == ["case-seed"]
    assert quality["missing_task_hash_case_ids"] == ["case-seed"]
    assert quality["missing_reviewer_case_ids"] == ["case-seed"]


def test_evaluate_benchmark_quality_enforces_strict_corpus_rules() -> None:
    result = evaluate_benchmark_quality(
        [
            _case(
                "case-real",
                source={
                    "case_source_type": "real_public_site",
                    "task_packet_hash": "hash-1",
                },
                expectation={"reviewed_by": "human-reviewer"},
            ),
            _case("case-missing", review_status="needs_review"),
        ],
        BenchmarkQualityConfig(
            require_case_source=True,
            require_task_hash=True,
            require_expected_reviewer=True,
            allowed_source_types={"real_public_site", "synthetic_fixture"},
            min_reviewed_case_ratio=1.0,
        ),
    )

    assert result["passed"] is False
    assert "reviewed_case_ratio 0.5000 below required 1.0000" in result["violations"]
    assert "cases missing source metadata: case-missing" in result["violations"]
    assert "cases missing task/source hash metadata: case-missing" in result["violations"]
    assert "cases missing expected-output reviewer metadata: case-missing" in result["violations"]
    assert "benchmark source types outside allowed set: unspecified" in result["violations"]


def test_evaluate_benchmark_quality_passes_reviewed_traced_case() -> None:
    result = evaluate_benchmark_quality(
        [
            _case(
                "case-real",
                source={
                    "case_source_type": "real_public_site",
                    "task_packet_hash": "hash-1",
                },
                expectation={"reviewed_by": "human-reviewer"},
            )
        ],
        BenchmarkQualityConfig(
            require_case_source=True,
            require_task_hash=True,
            require_expected_reviewer=True,
            allowed_source_types={"real_public_site"},
            min_reviewed_case_ratio=1.0,
        ),
    )

    assert result["passed"] is True
    assert result["violations"] == []
