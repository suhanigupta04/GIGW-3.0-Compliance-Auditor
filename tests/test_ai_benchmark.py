from __future__ import annotations

from app.ai.benchmark import (
    evaluate_benchmark_cases,
    evaluate_candidate_expectation,
    load_benchmark_cases,
    summarize_benchmark_results,
)


def _task() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "Homepage title",
        "severity": "medium",
        "primary_method": "nlp",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "allowed_output_statuses": ["partial", "abstain"],
        "allowed_final_statuses": [],
        "final_judgement_allowed": False,
        "execution_allowed": True,
        "confidence_ceiling": 0.55,
        "evidence_ids": ["ev:title", "ev:heading"],
        "evidence_items": [
            {
                "evidence_id": "ev:title",
                "page_url": "https://example.gov.in/",
                "source_layer": "html",
                "evidence_type": "title",
                "key": "title",
            }
        ],
        "ai_roles": ["nlp"],
        "limitations": ["Fixture does not permit final compliance judgement."],
    }


def _candidate(**overrides: object) -> dict:
    candidate = {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 9",
        "evidence_ids": ["ev:title"],
        "reasoning_summary": "The title evidence is present, but this is only bounded evidence.",
    }
    candidate.update(overrides)
    return candidate


def _visual_task() -> dict:
    task = _task()
    task.update(
        {
            "task_id": "ai:Q01:homepage",
            "clause_id": "Q01",
            "title": "Government emblem/logo prominently displayed",
            "primary_method": "vlm",
            "reference": "GIGW 3.0 Quality Guideline 1",
            "ai_roles": ["vlm_judgement"],
            "visual_inputs": [
                {
                    "input_id": "vlm_input_001",
                    "page_url": "https://example.gov.in/",
                    "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                }
            ],
        }
    )
    return task


def _visual_candidate(**overrides: object) -> dict:
    candidate = {
        "task_id": "ai:Q01:homepage",
        "clause_id": "Q01",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 1",
        "evidence_ids": ["ev:title"],
        "visual_input_ids": ["vlm_input_001"],
        "reasoning_summary": "The homepage screenshot is cited for bounded visual review.",
    }
    candidate.update(overrides)
    return candidate


def test_ai_benchmark_accepts_reviewed_candidate() -> None:
    result = evaluate_candidate_expectation(
        case_id="case-q09-title-partial",
        candidate=_candidate(),
        task=_task(),
        expectation={
            "expected_valid": True,
            "expected_status": "partial",
            "required_evidence_ids": ["ev:title"],
            "max_confidence": 0.55,
            "required_reasoning_terms": ["title evidence"],
        },
    )

    assert result.passed
    assert result.to_dict()["validation"]["valid"] is True


def test_ai_benchmark_rejects_wrong_status_and_missing_evidence() -> None:
    result = evaluate_candidate_expectation(
        case_id="case-q09-bad",
        candidate=_candidate(status="abstain", evidence_ids=[]),
        task=_task(),
        expectation={
            "expected_valid": True,
            "expected_status": "partial",
            "required_evidence_ids": ["ev:title"],
        },
    )

    assert not result.passed
    assert any("status mismatch" in error for error in result.errors)
    assert any("missing required evidence_ids" in error for error in result.errors)


def test_ai_benchmark_catches_overconfidence() -> None:
    result = evaluate_candidate_expectation(
        case_id="case-q09-overconfident",
        candidate=_candidate(confidence=0.54),
        task=_task(),
        expectation={"expected_valid": True, "max_confidence": 0.4},
    )

    assert not result.passed
    assert any("confidence above expected maximum" in error for error in result.errors)


def test_ai_benchmark_checks_required_visual_input_ids() -> None:
    result = evaluate_candidate_expectation(
        case_id="case-q01-visual",
        candidate=_visual_candidate(visual_input_ids=[]),
        task=_visual_task(),
        expectation={
            "expected_valid": True,
            "expected_status": "partial",
            "required_evidence_ids": ["ev:title"],
            "required_visual_input_ids": ["vlm_input_001"],
        },
    )

    assert not result.passed
    assert any("visual_input_id" in error for error in result.errors)


def test_ai_benchmark_summary_counts_failures() -> None:
    passed = evaluate_candidate_expectation(
        case_id="pass",
        candidate=_candidate(),
        task=_task(),
        expectation={"expected_status": "partial"},
    )
    failed = evaluate_candidate_expectation(
        case_id="fail",
        candidate=_candidate(evidence_ids=[]),
        task=_task(),
        expectation={"required_evidence_ids": ["ev:title"]},
    )

    summary = summarize_benchmark_results([passed, failed])

    assert summary == {
        "total_cases": 2,
        "passed_cases": 1,
        "failed_cases": 1,
        "pass_rate": 0.5,
        "failed_case_ids": ["fail"],
    }


def test_ai_benchmark_loads_json_cases(tmp_path) -> None:
    benchmark_file = tmp_path / "ai_benchmark.json"
    benchmark_file.write_text(
        """
        {
          "cases": [
            {
              "case_id": "loaded-pass",
              "review_status": "reviewed",
              "task": {
                "task_id": "ai:Q09:homepage",
                "clause_id": "Q09",
                "domain": "quality",
                "title": "Homepage title",
                "severity": "medium",
                "primary_method": "nlp",
                "reference": "GIGW 3.0 Quality Guideline 9",
                "allowed_output_statuses": ["partial", "abstain"],
                "allowed_final_statuses": [],
                "final_judgement_allowed": false,
                "execution_allowed": true,
                "confidence_ceiling": 0.55,
                "evidence_ids": ["ev:title"],
                "evidence_items": [],
                "ai_roles": ["nlp"],
                "limitations": []
              },
              "candidate": {
                "task_id": "ai:Q09:homepage",
                "clause_id": "Q09",
                "status": "partial",
                "confidence": 0.5,
                "reference": "GIGW 3.0 Quality Guideline 9",
                "evidence_ids": ["ev:title"],
                "reasoning_summary": "The title evidence is present."
              },
              "expectation": {
                "expected_valid": true,
                "expected_status": "partial",
                "required_evidence_ids": ["ev:title"]
              }
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    cases = load_benchmark_cases(benchmark_file)
    results = evaluate_benchmark_cases(cases)
    summary = summarize_benchmark_results(results)

    assert cases[0]["case_id"] == "loaded-pass"
    assert results[0].passed
    assert summary["passed_cases"] == 1


def test_ai_benchmark_rejects_unreviewed_cases_by_default(tmp_path) -> None:
    benchmark_file = tmp_path / "ai_benchmark_seed.json"
    benchmark_file.write_text(
        """
        {
          "cases": [
            {
              "case_id": "seeded-case",
              "review_status": "needs_review",
              "task": {},
              "candidate": {},
              "expectation": {}
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    try:
        load_benchmark_cases(benchmark_file)
    except ValueError as exc:
        assert "is not reviewed" in str(exc)
    else:
        raise AssertionError("Expected unreviewed benchmark seed to be rejected.")


def test_ai_benchmark_can_load_unreviewed_cases_for_debugging(tmp_path) -> None:
    benchmark_file = tmp_path / "ai_benchmark_seed.json"
    benchmark_file.write_text(
        """
        {
          "cases": [
            {
              "case_id": "seeded-case",
              "review_status": "needs_review",
              "task": {},
              "candidate": {},
              "expectation": {}
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    cases = load_benchmark_cases(benchmark_file, require_reviewed=False)

    assert cases[0]["case_id"] == "seeded-case"


def test_ai_benchmark_rejects_duplicate_case_ids(tmp_path) -> None:
    benchmark_file = tmp_path / "ai_benchmark.json"
    benchmark_file.write_text(
        """
        {
          "cases": [
            {
              "case_id": "duplicate",
              "review_status": "reviewed",
              "task": {},
              "candidate": {},
              "expectation": {}
            },
            {
              "case_id": "duplicate",
              "review_status": "reviewed",
              "task": {},
              "candidate": {},
              "expectation": {}
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    try:
        load_benchmark_cases(benchmark_file)
    except ValueError as exc:
        assert "Duplicate benchmark case_id" in str(exc)
    else:
        raise AssertionError("Expected duplicate benchmark case IDs to be rejected.")


def test_ai_benchmark_can_load_live_adapter_cases_without_candidate(tmp_path) -> None:
    benchmark_file = tmp_path / "live_adapter_benchmark.json"
    benchmark_file.write_text(
        """
        {
          "cases": [
            {
              "case_id": "live-case",
              "review_status": "reviewed",
              "task": {},
              "expectation": {}
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    cases = load_benchmark_cases(benchmark_file, require_candidate=False)

    assert cases[0]["case_id"] == "live-case"
