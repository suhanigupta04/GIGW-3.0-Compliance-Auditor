from __future__ import annotations

import json

from app.ai.benchmark_seed import (
    load_ai_task_plan,
    seed_benchmark_cases_from_task_plan,
)


def _task(task_id: str, clause_id: str, ready: bool = True) -> dict:
    return {
        "task_id": task_id,
        "clause_id": clause_id,
        "reference": f"GIGW 3.0 Quality Guideline {clause_id[1:]}",
        "catalog_record_hash": f"hash-{clause_id}",
        "ready_for_ai": ready,
        "allowed_output_statuses": ["partial", "abstain"],
        "evidence_ids": [f"ev:{clause_id}"],
    }


def _visual_task(task_id: str = "ai:Q01:home") -> dict:
    task = _task(task_id, "Q01")
    task.update(
        {
            "primary_method": "vlm",
            "ai_roles": ["vlm_judgement", "rag_mapping"],
            "processing_layers": {
                "retrieval_grounding": {"layer": "rag", "enabled": True},
                "judgement": {"layer": "vlm", "enabled": True},
            },
            "judgement_rubric": {
                "rubric_id": "q01_government_visual_identity_v1",
                "judgement_layer": "vlm",
            },
            "visual_inputs": [
                {
                    "input_id": "vlm_input_001",
                    "page_url": "https://example.gov.in/",
                    "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                    "evidence_ids": ["ev_screenshot_home"],
                }
            ],
        }
    )
    task["evidence_ids"] = ["ev_screenshot_home"]
    return task


def test_seed_benchmark_cases_from_ready_tasks_only_by_default() -> None:
    task_plan = {
        "schema_version": "1.0",
        "tasks": [
            _task("ai:Q09:home", "Q09"),
            _task("ai:Q10:home", "Q10", ready=False),
        ],
    }

    seeded = seed_benchmark_cases_from_task_plan(task_plan)

    assert seeded["review_required"] is True
    assert seeded["case_source_type"] == "audit_task_plan_seed"
    assert seeded["task_plan_hash"]
    assert seeded["case_count"] == 1
    assert seeded["cases"][0]["case_id"] == "review:ai:Q09:home"
    assert seeded["cases"][0]["review_status"] == "needs_review"
    assert seeded["cases"][0]["source"]["case_source_type"] == "audit_task_plan_seed"
    assert seeded["cases"][0]["source"]["task_plan_hash"] == seeded["task_plan_hash"]
    assert seeded["cases"][0]["source"]["task_packet_hash"]
    assert seeded["cases"][0]["source"]["ready_for_ai"] is True
    assert seeded["cases"][0]["review"]["review_decision"] == "pending"
    assert seeded["cases"][0]["expectation"]["expected_status"] == "abstain"
    assert seeded["cases"][0]["expectation"]["max_confidence"] == 0.0


def test_seed_benchmark_cases_include_visual_review_guidance() -> None:
    task_plan = {
        "schema_version": "1.0",
        "tasks": [_visual_task()],
    }

    seeded = seed_benchmark_cases_from_task_plan(task_plan)
    case = seeded["cases"][0]

    assert case["candidate"]["visual_input_ids"] == []
    assert case["expectation"]["required_visual_input_ids"] == []
    assert case["expectation"]["review_guidance"]["visual_input_ids_to_review"] == ["vlm_input_001"]
    assert case["expectation"]["review_guidance"]["visual_evidence_ids_to_review"] == ["ev_screenshot_home"]
    assert case["expectation"]["review_guidance"]["evidence_ids_to_review"] == ["ev_screenshot_home"]
    assert case["expectation"]["review_guidance"]["judgement_rubric"]["rubric_id"] == (
        "q01_government_visual_identity_v1"
    )
    assert case["expectation"]["review_guidance"]["processing_layers"]["judgement"]["layer"] == "vlm"


def test_seed_benchmark_cases_can_filter_clause_and_limit() -> None:
    task_plan = {
        "schema_version": "1.0",
        "tasks": [
            _task("ai:Q09:home", "Q09"),
            _task("ai:Q10:home", "Q10"),
            _task("ai:Q11:home", "Q11"),
        ],
    }

    seeded = seed_benchmark_cases_from_task_plan(
        task_plan,
        clause_ids={"Q10", "Q11"},
        limit=1,
        case_source_type="real_public_site",
        source_label="audit-run-001",
    )

    assert seeded["case_count"] == 1
    assert seeded["case_source_type"] == "real_public_site"
    assert seeded["source_label"] == "audit-run-001"
    assert seeded["cases"][0]["source"]["clause_id"] == "Q10"
    assert seeded["cases"][0]["source"]["source_label"] == "audit-run-001"


def test_seed_benchmark_cases_can_filter_primary_method() -> None:
    task_plan = {
        "schema_version": "1.0",
        "tasks": [
            _task("ai:Q09:home", "Q09"),
            _visual_task("ai:Q01:home"),
        ],
    }

    seeded = seed_benchmark_cases_from_task_plan(task_plan, primary_methods={"vlm"})

    assert seeded["case_count"] == 1
    assert seeded["cases"][0]["task"]["clause_id"] == "Q01"
    assert seeded["cases"][0]["task"]["primary_method"] == "vlm"


def test_seed_benchmark_cases_can_include_blocked_tasks() -> None:
    task_plan = {
        "schema_version": "1.0",
        "tasks": [_task("ai:Q10:home", "Q10", ready=False)],
    }

    seeded = seed_benchmark_cases_from_task_plan(task_plan, ready_only=False)

    assert seeded["case_count"] == 1
    assert seeded["cases"][0]["task"]["ready_for_ai"] is False


def test_load_ai_task_plan_validates_shape(tmp_path) -> None:
    task_plan_file = tmp_path / "ai_task_plan.json"
    task_plan_file.write_text(
        json.dumps({"schema_version": "1.0", "tasks": [_task("ai:Q09:home", "Q09")]}),
        encoding="utf-8",
    )

    loaded = load_ai_task_plan(task_plan_file)

    assert loaded["tasks"][0]["clause_id"] == "Q09"
