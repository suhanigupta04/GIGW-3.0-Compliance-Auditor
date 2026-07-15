from __future__ import annotations

import json

from app.core.config import reset_settings_cache
from scripts.run_ai_benchmark_adapter import run_cli


def test_run_ai_benchmark_adapter_cli_uses_configured_fail_closed_adapter(
    tmp_path,
    capsys,
    monkeypatch,
) -> None:
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "none")
    reset_settings_cache()
    benchmark_file = tmp_path / "benchmark.json"
    output_file = tmp_path / "report.json"
    benchmark_file.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "case-q09",
                        "review_status": "reviewed",
                        "task": {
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
                            "official_clause_context": {},
                            "automation_context": {},
                            "allowed_output_statuses": ["partial", "abstain"],
                            "allowed_final_statuses": [],
                            "final_judgement_allowed": False,
                            "execution_allowed": True,
                            "confidence_ceiling": 0.55,
                            "evidence_ids": ["ev:title"],
                            "evidence_items": [],
                            "visual_inputs": [],
                            "ai_roles": ["nlp"],
                            "limitations": [],
                        },
                        "expectation": {
                            "expected_valid": True,
                            "expected_status": "abstain",
                            "max_confidence": 0.0,
                        },
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    exit_code = run_cli([str(benchmark_file), "-o", str(output_file)])
    output = capsys.readouterr()
    report = json.loads(output_file.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert "AI adapter benchmark: 1/1 passed" in output.out
    assert report["adapter_id"] == "abstain/no_model_configured"
    assert report["gate"]["passed"] is True
    assert report["results"][0]["candidate"]["status"] == "abstain"
    reset_settings_cache()


def test_run_ai_benchmark_adapter_cli_returns_gate_failure(tmp_path, capsys) -> None:
    benchmark_file = tmp_path / "benchmark.json"
    benchmark_file.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "case_id": "case-q09",
                        "review_status": "reviewed",
                        "task": {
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
                            "official_clause_context": {},
                            "automation_context": {},
                            "allowed_output_statuses": ["partial", "abstain"],
                            "allowed_final_statuses": [],
                            "final_judgement_allowed": False,
                            "execution_allowed": True,
                            "confidence_ceiling": 0.55,
                            "evidence_ids": ["ev:title"],
                            "evidence_items": [],
                            "visual_inputs": [],
                            "ai_roles": ["nlp"],
                            "limitations": [],
                        },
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

    exit_code = run_cli([str(benchmark_file)])
    output = capsys.readouterr()

    assert exit_code == 1
    assert "AI adapter benchmark: 0/1 passed" in output.out
    assert "Gate violations:" in output.out
