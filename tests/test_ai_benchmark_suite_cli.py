from __future__ import annotations

import json

from scripts.run_ai_benchmark_suite import run_cli


def _task() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "domain": "quality",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "allowed_output_statuses": ["partial", "abstain"],
        "allowed_final_statuses": [],
        "final_judgement_allowed": False,
        "execution_allowed": True,
        "confidence_ceiling": 0.55,
        "evidence_ids": ["ev:title"],
        "primary_method": "nlp",
        "ai_roles": ["nlp"],
    }


def _write_benchmark(path, *, expected_status: str) -> None:
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "case-q09",
                        "review_status": "reviewed",
                        "task": _task(),
                        "expectation": {
                            "expected_valid": True,
                            "expected_status": expected_status,
                            "max_confidence": 0.0 if expected_status == "abstain" else 0.55,
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def test_run_ai_benchmark_suite_cli_passes(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    output_file = tmp_path / "suite.json"
    _write_benchmark(benchmark_file, expected_status="abstain")

    exit_code = run_cli(
        [
            str(benchmark_file),
            "-o",
            str(output_file),
            "--required-clause",
            "Q09",
            "--required-domain",
            "quality",
            "--required-method",
            "nlp",
            "--required-ai-role",
            "nlp",
            "--required-expected-status",
            "abstain",
        ]
    )
    output = capsys.readouterr()
    suite = json.loads(output_file.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert "AI benchmark suite: contract=pass, coverage=pass, quality=pass, adapter_gate=pass" in output.out
    assert suite["passed"] is True


def test_run_ai_benchmark_suite_cli_fails_adapter_gate(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    _write_benchmark(benchmark_file, expected_status="partial")

    exit_code = run_cli([str(benchmark_file)])
    output = capsys.readouterr()

    assert exit_code == 1
    assert "adapter_gate=fail" in output.out
    assert "Failed cases: case-q09" in output.out
