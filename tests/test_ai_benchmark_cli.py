from __future__ import annotations

import json

import pytest

from scripts.evaluate_ai_benchmark import run_cli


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
        "evidence_ids": ["ev:title"],
        "evidence_items": [],
        "ai_roles": ["nlp"],
        "limitations": [],
    }


def _candidate() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 9",
        "evidence_ids": ["ev:title"],
        "reasoning_summary": "The title evidence is present.",
    }


def _write_benchmark(path, *, review_status: str) -> None:
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "case-q09",
                        "review_status": review_status,
                        "task": _task(),
                        "candidate": _candidate(),
                        "expectation": {
                            "expected_valid": True,
                            "expected_status": "partial",
                            "required_evidence_ids": ["ev:title"],
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def test_evaluate_ai_benchmark_cli_scores_reviewed_cases(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "reviewed.json"
    _write_benchmark(benchmark_file, review_status="reviewed")

    exit_code = run_cli([str(benchmark_file)])
    output = capsys.readouterr()

    assert exit_code == 0
    assert "AI benchmark: 1/1 passed" in output.out


def test_evaluate_ai_benchmark_cli_rejects_unreviewed_cases(tmp_path) -> None:
    benchmark_file = tmp_path / "seed.json"
    _write_benchmark(benchmark_file, review_status="needs_review")

    with pytest.raises(ValueError, match="is not reviewed"):
        run_cli([str(benchmark_file)])


def test_evaluate_ai_benchmark_cli_allows_unreviewed_debug_mode(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "seed.json"
    _write_benchmark(benchmark_file, review_status="needs_review")

    exit_code = run_cli([str(benchmark_file), "--allow-unreviewed"])
    output = capsys.readouterr()

    assert exit_code == 0
    assert "AI benchmark: 1/1 passed" in output.out
