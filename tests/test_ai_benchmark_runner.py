from __future__ import annotations

from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.benchmark_runner import run_adapter_benchmark


def _task() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "Homepage title",
        "official_statement": "Official statement fixture.",
        "evaluator_action": "Evaluator action fixture.",
        "severity": "medium",
        "primary_method": "nlp",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "guideline_version": "GIGW 3.0",
        "catalog_record_hash": "hash-q09",
        "official_clause_context": {"statement": "Official statement fixture."},
        "automation_context": {},
        "allowed_output_statuses": ["partial", "abstain"],
        "allowed_final_statuses": [],
        "final_judgement_allowed": False,
        "execution_allowed": True,
        "confidence_ceiling": 0.55,
        "evidence_ids": ["ev:title"],
        "evidence_items": [
            {
                "evidence_id": "ev:title",
                "page_url": "https://example.gov.in/",
                "source_layer": "html",
                "evidence_type": "title",
                "key": "title",
            }
        ],
        "visual_inputs": [],
        "ai_roles": ["nlp"],
        "limitations": [],
    }


def _candidate(**overrides: object) -> dict:
    candidate = {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 9",
        "evidence_ids": ["ev:title"],
        "reasoning_summary": "The title evidence is present.",
    }
    candidate.update(overrides)
    return candidate


def _case() -> dict:
    return {
        "case_id": "case-q09",
        "review_status": "reviewed",
        "task": _task(),
        "expectation": {
            "expected_valid": True,
            "expected_status": "partial",
            "required_evidence_ids": ["ev:title"],
            "max_confidence": 0.55,
        },
    }


def test_run_adapter_benchmark_scores_live_adapter_candidate() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={"ai:Q09:homepage": _candidate()}
    )

    report = run_adapter_benchmark([_case()], adapter)

    assert report["summary"]["passed_cases"] == 1
    assert report["summary"]["failed_cases"] == 0
    assert report["results"][0]["passed"] is True
    assert report["results"][0]["candidate"]["status"] == "partial"
    assert report["results"][0]["provenance"]["candidate_hash"]
    assert report["metrics"]["per_clause"]["Q09"]["pass_rate"] == 1.0
    assert report["metrics"]["candidate_status_counts"] == {"partial": 1}


def test_run_adapter_benchmark_reports_failed_expectation() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={"ai:Q09:homepage": _candidate(status="abstain", evidence_ids=[])}
    )

    report = run_adapter_benchmark([_case()], adapter)

    assert report["summary"]["passed_cases"] == 0
    assert report["summary"]["failed_cases"] == 1
    assert report["summary"]["failed_case_ids"] == ["case-q09"]
    assert any("status mismatch" in error for error in report["results"][0]["errors"])


def test_run_adapter_benchmark_reports_adapter_errors() -> None:
    class ErrorAdapter:
        adapter_id = "test/error"

        def generate(self, task):  # noqa: ANN001 - protocol test double.
            raise RuntimeError("model service unavailable")

    report = run_adapter_benchmark([_case()], ErrorAdapter())

    assert report["adapter_id"] == "test/error"
    assert report["summary"]["adapter_error_count"] == 1
    assert report["summary"]["failed_cases"] == 1
    assert report["results"][0]["errors"] == ["adapter_error"]
    assert report["results"][0]["adapter_error"] == "model service unavailable"
