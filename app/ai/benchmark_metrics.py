from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean
from typing import Any


def _clause_id(result: dict[str, Any]) -> str:
    validation = result.get("validation") or {}
    normalized = validation.get("normalized") or {}
    candidate = result.get("candidate") or {}
    return str(
        normalized.get("clause_id")
        or candidate.get("clause_id")
        or result.get("clause_id")
        or "unknown"
    )


def _candidate_status(result: dict[str, Any]) -> str:
    validation = result.get("validation") or {}
    normalized = validation.get("normalized") or {}
    candidate = result.get("candidate") or {}
    return str(normalized.get("status") or candidate.get("status") or "unknown")


def _confidence(result: dict[str, Any]) -> float | None:
    validation = result.get("validation") or {}
    normalized = validation.get("normalized") or {}
    candidate = result.get("candidate") or {}
    value = normalized.get("confidence", candidate.get("confidence"))
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def _error_taxonomy(errors: list[str]) -> set[str]:
    joined = "\n".join(errors).lower()
    categories: set[str] = set()
    if "adapter_error" in errors:
        categories.add("adapter_error")
    if "status mismatch" in joined or "status " in joined:
        categories.add("status_error")
    if "evidence" in joined:
        categories.add("evidence_citation_error")
    if "confidence" in joined:
        categories.add("confidence_error")
    if "validity mismatch" in joined or "must" in joined or "schema" in joined:
        categories.add("validation_error")
    if not categories and errors:
        categories.add("other_error")
    return categories


def build_benchmark_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Build aggregate diagnostics for AI benchmark results."""

    by_clause: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "passed": 0, "failed": 0}
    )
    expected_status_counts: Counter[str] = Counter()
    candidate_status_counts: Counter[str] = Counter()
    error_counts: Counter[str] = Counter()
    confidence_values: list[float] = []

    for result in results:
        clause_id = _clause_id(result)
        passed = bool(result.get("passed"))
        by_clause[clause_id]["total"] += 1
        by_clause[clause_id]["passed" if passed else "failed"] += 1

        validation = result.get("validation") or {}
        normalized = validation.get("normalized") or {}
        expected_status = str(
            result.get("expected_status")
            or result.get("expectation", {}).get("expected_status")
            or "unknown"
        )
        if expected_status != "unknown":
            expected_status_counts[expected_status] += 1

        candidate_status = _candidate_status(result)
        candidate_status_counts[candidate_status] += 1

        confidence = _confidence(result)
        if confidence is not None:
            confidence_values.append(confidence)

        errors = [str(error) for error in result.get("errors") or []]
        error_counts.update(_error_taxonomy(errors))
        if validation and not validation.get("valid", True):
            error_counts["validation_error"] += 1
        if expected_status != "unknown" and normalized.get("status") != expected_status:
            error_counts["status_error"] += 1

    per_clause = {
        clause_id: {
            **counts,
            "pass_rate": round(counts["passed"] / counts["total"], 4)
            if counts["total"]
            else 0.0,
        }
        for clause_id, counts in sorted(by_clause.items())
    }

    return {
        "per_clause": per_clause,
        "expected_status_counts": dict(sorted(expected_status_counts.items())),
        "candidate_status_counts": dict(sorted(candidate_status_counts.items())),
        "error_counts": dict(sorted(error_counts.items())),
        "confidence": {
            "count": len(confidence_values),
            "min": round(min(confidence_values), 4) if confidence_values else None,
            "max": round(max(confidence_values), 4) if confidence_values else None,
            "mean": round(mean(confidence_values), 4) if confidence_values else None,
        },
    }
