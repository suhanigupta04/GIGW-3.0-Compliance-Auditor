from __future__ import annotations

import json

from scripts.validate_ai_benchmark import run_cli


def _task() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "allowed_output_statuses": ["partial", "abstain"],
        "allowed_final_statuses": [],
        "final_judgement_allowed": False,
        "execution_allowed": True,
        "confidence_ceiling": 0.55,
        "evidence_ids": ["ev:title"],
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


def _write_benchmark(path, *, expected_status: str = "partial") -> None:
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "case-q09",
                        "review_status": "reviewed",
                        "task": _task(),
                        "candidate": _candidate(),
                        "expectation": {
                            "expected_valid": True,
                            "expected_status": expected_status,
                            "required_evidence_ids": ["ev:title"],
                            "max_confidence": 0.55,
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def test_validate_ai_benchmark_cli_passes_valid_contract(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    _write_benchmark(benchmark_file)

    exit_code = run_cli([str(benchmark_file)])
    output = capsys.readouterr()

    assert exit_code == 0
    assert "AI benchmark contract: 1/1 valid" in output.out


def test_validate_ai_benchmark_cli_fails_invalid_contract(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    _write_benchmark(benchmark_file, expected_status="pass")

    exit_code = run_cli([str(benchmark_file)])
    output = capsys.readouterr()

    assert exit_code == 1
    assert "AI benchmark contract: 0/1 valid" in output.out
    assert "Invalid cases: case-q09" in output.out
