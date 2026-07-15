import json

from scripts.check_ai_layer_readiness import run_cli


def test_check_ai_layer_readiness_cli_accepts_browser_layer(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    report_file = tmp_path / "browser-report.json"
    benchmark_file.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "browser-a10",
                        "review_status": "reviewed",
                        "source": {
                            "case_source_type": "reviewed_regression_fixture",
                            "task_packet_hash": "hash-browser-a10",
                        },
                        "review": {
                            "reviewed_by": "reviewer",
                            "review_decision": "accepted",
                        },
                        "task": {
                            "task_id": "task-browser-a10",
                            "clause_id": "A10",
                            "primary_method": "browser_automation",
                            "ai_roles": ["rag_mapping", "browser_judgement"],
                        },
                        "expectation": {
                            "expected_valid": True,
                            "expected_status": "partial",
                            "required_evidence_ids": ["ev-browser-a10"],
                            "reviewed_by": "reviewer",
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    report_file.write_text(
        json.dumps(
            {
                "summary": {
                    "pass_rate": 1.0,
                    "failed_cases": 0,
                    "adapter_error_count": 0,
                },
                "metrics": {
                    "error_counts": {},
                    "per_clause": {
                        "A10": {
                            "total": 1,
                            "passed": 1,
                            "failed": 0,
                            "pass_rate": 1.0,
                        }
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    exit_code = run_cli(
        [
            str(benchmark_file),
            "--layer",
            "browser_judgement",
            "--browser-report",
            str(report_file),
        ]
    )

    output = capsys.readouterr().out
    assert exit_code == 1
    assert "AI layer readiness for browser_judgement: blocked" in output
    assert "browser_judgement" in output
