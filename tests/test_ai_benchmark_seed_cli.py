from __future__ import annotations

import json

from scripts.seed_ai_benchmark import main


def test_seed_ai_benchmark_cli_writes_provenance_rich_seed_file(tmp_path, monkeypatch, capsys) -> None:
    task_plan_file = tmp_path / "ai_task_plan.json"
    output_file = tmp_path / "benchmark_seed.json"
    task_plan_file.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "tasks": [
                    {
                        "task_id": "ai:Q09:home",
                        "clause_id": "Q09",
                        "reference": "GIGW 3.0 Quality Guideline 9",
                        "catalog_record_hash": "hash-Q09",
                        "ready_for_ai": True,
                        "allowed_output_statuses": ["partial", "abstain"],
                        "evidence_ids": ["ev:Q09"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "seed_ai_benchmark.py",
            str(task_plan_file),
            "-o",
            str(output_file),
            "--case-source-type",
            "real_public_site",
            "--source-label",
            "audit-run-001",
        ],
    )

    exit_code = main()
    output = capsys.readouterr()
    seeded = json.loads(output_file.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert "Seeded 1 AI benchmark review cases" in output.out
    assert seeded["case_source_type"] == "real_public_site"
    assert seeded["source_label"] == "audit-run-001"
    assert seeded["task_plan_hash"]
    assert seeded["cases"][0]["source"]["task_packet_hash"]
    assert seeded["cases"][0]["review"]["review_decision"] == "pending"


def test_seed_ai_benchmark_cli_can_seed_visual_only_cases(tmp_path, monkeypatch, capsys) -> None:
    task_plan_file = tmp_path / "ai_task_plan.json"
    output_file = tmp_path / "visual_benchmark_seed.json"
    task_plan_file.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "tasks": [
                    {
                        "task_id": "ai:Q09:home",
                        "clause_id": "Q09",
                        "reference": "GIGW 3.0 Quality Guideline 9",
                        "catalog_record_hash": "hash-Q09",
                        "ready_for_ai": True,
                        "primary_method": "nlp",
                        "allowed_output_statuses": ["partial", "abstain"],
                        "evidence_ids": ["ev:Q09"],
                    },
                    {
                        "task_id": "ai:Q01:home",
                        "clause_id": "Q01",
                        "reference": "GIGW 3.0 Quality Guideline 1",
                        "catalog_record_hash": "hash-Q01",
                        "ready_for_ai": True,
                        "primary_method": "vlm",
                        "allowed_output_statuses": ["partial", "abstain"],
                        "evidence_ids": ["ev:Q01"],
                        "judgement_rubric": {
                            "rubric_id": "q01_government_visual_identity_v1",
                            "judgement_layer": "vlm",
                        },
                        "visual_inputs": [{"input_id": "vlm_input_001", "evidence_ids": ["ev:Q01"]}],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "seed_ai_benchmark.py",
            str(task_plan_file),
            "-o",
            str(output_file),
            "--visual-only",
            "--clause",
            "Q01",
        ],
    )

    exit_code = main()
    output = capsys.readouterr()
    seeded = json.loads(output_file.read_text(encoding="utf-8"))

    assert exit_code == 0
    assert "Seeded 1 AI benchmark review cases" in output.out
    assert seeded["case_count"] == 1
    assert seeded["cases"][0]["task"]["primary_method"] == "vlm"
    assert seeded["cases"][0]["expectation"]["review_guidance"]["judgement_rubric"]["rubric_id"] == (
        "q01_government_visual_identity_v1"
    )
