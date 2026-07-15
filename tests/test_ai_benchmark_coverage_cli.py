from __future__ import annotations

import json

from scripts.check_ai_benchmark_coverage import run_cli


def _benchmark_file(path) -> None:
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "case-q09",
                        "review_status": "reviewed",
                        "task": {
                            "clause_id": "Q09",
                            "domain": "quality",
                            "primary_method": "nlp",
                            "ai_roles": ["nlp"],
                        },
                        "expectation": {"expected_status": "partial"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )


def test_check_ai_benchmark_coverage_cli_passes(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    _benchmark_file(benchmark_file)

    exit_code = run_cli(
        [
            str(benchmark_file),
            "--required-clause",
            "Q09",
            "--required-domain",
            "quality",
            "--required-method",
            "nlp",
            "--required-ai-role",
            "nlp",
            "--required-expected-status",
            "partial",
        ]
    )
    output = capsys.readouterr()

    assert exit_code == 0
    assert "AI benchmark coverage: 1 cases, 1 clauses, 1 domains" in output.out


def test_check_ai_benchmark_coverage_cli_reports_violations(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    _benchmark_file(benchmark_file)

    exit_code = run_cli(
        [
            str(benchmark_file),
            "--min-total-cases",
            "2",
            "--required-clause",
            "A01",
            "--required-domain",
            "accessibility",
        ]
    )
    output = capsys.readouterr()

    assert exit_code == 1
    assert "Coverage violations:" in output.out
    assert "missing required clause coverage: A01" in output.out
