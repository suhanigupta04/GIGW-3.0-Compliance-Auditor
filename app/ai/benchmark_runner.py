from __future__ import annotations

from typing import Any

from app.ai.adapters import AIAdapter
from app.ai.benchmark import (
    evaluate_candidate_expectation,
    summarize_benchmark_results,
)
from app.ai.benchmark_metrics import build_benchmark_metrics
from app.ai.provenance import build_ai_task_provenance, build_candidate_provenance


def _adapter_id(adapter: AIAdapter) -> str:
    return str(getattr(adapter, "adapter_id", adapter.__class__.__name__))


def run_adapter_benchmark(
    cases: list[dict[str, Any]],
    adapter: AIAdapter,
) -> dict[str, Any]:
    """Run a live AI adapter against reviewed benchmark tasks and score outputs."""

    scored_results = []
    benchmark_results = []

    for case in cases:
        case_id = str(case["case_id"])
        task = case["task"]
        task_provenance = build_ai_task_provenance(task)
        try:
            candidate = adapter.generate(task)
        except Exception as error:  # pragma: no cover - adapter failures vary.
            scored_results.append(
                {
                    "case_id": case_id,
                    "passed": False,
                    "clause_id": task.get("clause_id"),
                    "expected_status": case.get("expectation", {}).get("expected_status"),
                    "errors": ["adapter_error"],
                    "warnings": [],
                    "adapter_error": str(error),
                    "candidate": None,
                    "provenance": task_provenance,
                }
            )
            continue

        result = evaluate_candidate_expectation(
            case_id=case_id,
            candidate=candidate,
            task=task,
            expectation=case["expectation"],
        )
        benchmark_results.append(result)
        scored = result.to_dict()
        scored["clause_id"] = task.get("clause_id")
        scored["expected_status"] = case.get("expectation", {}).get("expected_status")
        scored["candidate"] = candidate
        scored["provenance"] = {
            **task_provenance,
            **build_candidate_provenance(candidate),
        }
        scored_results.append(scored)

    summary = summarize_benchmark_results(benchmark_results)
    adapter_error_count = sum(
        1 for result in scored_results if "adapter_error" in result.get("errors", [])
    )
    failed_case_ids = [
        result["case_id"]
        for result in scored_results
        if not bool(result.get("passed"))
    ]
    summary.update(
        {
            "total_cases": len(scored_results),
            "adapter_error_count": adapter_error_count,
            "failed_cases": len(failed_case_ids),
            "failed_case_ids": failed_case_ids,
            "passed_cases": len(scored_results) - len(failed_case_ids),
            "pass_rate": (
                round((len(scored_results) - len(failed_case_ids)) / len(scored_results), 4)
                if scored_results
                else 0.0
            ),
        }
    )

    return {
        "schema_version": "1.0",
        "adapter_id": _adapter_id(adapter),
        "summary": summary,
        "metrics": build_benchmark_metrics(scored_results),
        "results": scored_results,
    }
