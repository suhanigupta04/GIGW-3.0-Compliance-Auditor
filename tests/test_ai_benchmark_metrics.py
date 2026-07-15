from __future__ import annotations

from app.ai.benchmark_metrics import build_benchmark_metrics


def test_build_benchmark_metrics_groups_by_clause_and_status() -> None:
    metrics = build_benchmark_metrics(
        [
            {
                "case_id": "pass-q09",
                "clause_id": "Q09",
                "expected_status": "partial",
                "passed": True,
                "candidate": {"status": "partial", "confidence": 0.4},
                "validation": {
                    "valid": True,
                    "normalized": {
                        "clause_id": "Q09",
                        "status": "partial",
                        "confidence": 0.4,
                    },
                },
                "errors": [],
            },
            {
                "case_id": "fail-q09",
                "clause_id": "Q09",
                "expected_status": "partial",
                "passed": False,
                "candidate": {"status": "abstain", "confidence": 0.0},
                "validation": {
                    "valid": True,
                    "normalized": {
                        "clause_id": "Q09",
                        "status": "abstain",
                        "confidence": 0.0,
                    },
                },
                "errors": ["status mismatch: expected 'partial', got 'abstain'."],
            },
            {
                "case_id": "fail-q10",
                "clause_id": "Q10",
                "expected_status": "partial",
                "passed": False,
                "candidate": {"status": "partial", "confidence": 0.8},
                "validation": {"valid": False, "normalized": {"clause_id": "Q10"}},
                "errors": ["confidence above expected maximum: 0.8 > 0.5."],
            },
        ]
    )

    assert metrics["per_clause"]["Q09"] == {
        "total": 2,
        "passed": 1,
        "failed": 1,
        "pass_rate": 0.5,
    }
    assert metrics["per_clause"]["Q10"]["failed"] == 1
    assert metrics["expected_status_counts"] == {"partial": 3}
    assert metrics["candidate_status_counts"] == {"abstain": 1, "partial": 2}
    assert metrics["error_counts"]["status_error"] >= 1
    assert metrics["error_counts"]["confidence_error"] == 1
    assert metrics["error_counts"]["validation_error"] == 1
    assert metrics["confidence"] == {
        "count": 3,
        "min": 0.0,
        "max": 0.8,
        "mean": 0.4,
    }
