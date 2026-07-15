from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.runner import AIExecutionConfig, run_ai_task_plan


def _ready_task() -> dict:
    return {
        "task_id": "ai_task_q09",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "About us",
        "official_statement": "Official statement fixture.",
        "evaluator_action": "Evaluator action fixture.",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "guideline_version": "GIGW 3.0",
        "catalog_record_hash": "hash",
        "severity": "major",
        "primary_method": "nlp",
        "ai_roles": ["nlp_judgement"],
        "evidence_ids": ["ev_1"],
        "evidence_items": [
            {
                "evidence_id": "ev_1",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/about",
                "key": "visible_text_sample",
                "summary": "About page text evidence.",
                "value": "About the department.",
                "confidence": 1.0,
                "evidence_quality": "verified",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": False,
        "allowed_final_statuses": [],
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.7,
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": ["Fixture allows bounded observations only."],
    }


def _plan(task: dict) -> dict:
    return {
        "schema_version": "1.0",
        "task_count": 1,
        "ready_task_count": 1 if task.get("ready_for_ai") else 0,
        "blocked_task_count": 0 if task.get("ready_for_ai") else 1,
        "tasks": [task],
        "summary": {},
    }


def test_ai_runner_accepts_valid_evidence_bound_candidate() -> None:
    task = _ready_task()
    adapter = StaticCandidateAIAdapter(
        {
            task["task_id"]: {
                "task_id": task["task_id"],
                "clause_id": "Q09",
                "status": "partial",
                "confidence": 0.6,
                "reference": task["reference"],
                "evidence_ids": ["ev_1"],
                "reasoning_summary": "The provided evidence supports only a bounded observation.",
            }
        }
    )

    result = run_ai_task_plan(_plan(task), adapter)

    assert result["summary"]["accepted_finding_count"] == 1
    assert result["accepted_findings"][0]["clause_id"] == "Q09"
    assert result["accepted_findings"][0]["evidence_locations"][0]["evidence_id"] == "ev_1"
    provenance = result["accepted_findings"][0]["metadata"]["ai_provenance"]
    assert provenance["request_hash"]
    assert provenance["candidate_hash"]
    assert provenance["validation_hash"]
    assert result["summary"]["rejected_output_count"] == 0
    assert "provenance_note" in result["summary"]
    manifest = result["execution_manifest"]
    assert manifest["outcome_counts"] == {"accepted": 1}
    assert manifest["records"][0]["task_id"] == task["task_id"]
    assert manifest["records"][0]["outcome"] == "accepted"
    assert manifest["records"][0]["judgement_layer"] == "nlp"
    assert manifest["records"][0]["evidence_id_count"] == 1
    assert manifest["records"][0]["provenance"]["validation_hash"]


def test_ai_runner_accepts_valid_visual_candidate_with_visual_citation() -> None:
    task = {
        **_ready_task(),
        "task_id": "ai_task_q01",
        "clause_id": "Q01",
        "title": "Government emblem/logo prominently displayed",
        "reference": "GIGW 3.0 Quality Guideline 1",
        "primary_method": "vlm",
        "ai_roles": ["vlm_judgement"],
        "evidence_ids": ["ev_1"],
        "visual_inputs": [
            {
                "input_id": "vlm_input_001",
                "page_url": "https://example.gov.in/",
                "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                "evidence_ids": ["ev_1"],
            }
        ],
    }
    adapter = StaticCandidateAIAdapter(
        {
            task["task_id"]: {
                "task_id": task["task_id"],
                "clause_id": "Q01",
                "status": "partial",
                "confidence": 0.4,
                "reference": task["reference"],
                "evidence_ids": ["ev_1"],
                "visual_input_ids": ["vlm_input_001"],
                "reasoning_summary": "The screenshot supports only a bounded visual observation.",
            }
        }
    )

    result = run_ai_task_plan(_plan(task), adapter)

    assert result["summary"]["accepted_finding_count"] == 1
    finding = result["accepted_findings"][0]
    assert finding["clause_id"] == "Q01"
    assert finding["method"] == "vlm"
    assert finding["metadata"]["visual_input_ids"] == ["vlm_input_001"]
    assert any(
        location.get("evidence_type") == "vlm_screenshot_input"
        and location.get("visual_input_id") == "vlm_input_001"
        for location in finding["evidence_locations"]
    )


def test_ai_runner_rejects_invalid_candidate_without_adding_finding() -> None:
    task = _ready_task()
    adapter = StaticCandidateAIAdapter(
        {
            task["task_id"]: {
                "task_id": task["task_id"],
                "clause_id": "Q09",
                "status": "partial",
                "confidence": 0.95,
                "reference": "Invented reference",
                "evidence_ids": ["ev_unknown"],
                "reasoning_summary": "This must fail validation.",
            }
        }
    )

    result = run_ai_task_plan(_plan(task), adapter)

    assert result["summary"]["accepted_finding_count"] == 0
    assert result["summary"]["rejected_output_count"] == 1
    assert result["rejected_outputs"][0]["clause_id"] == "Q09"
    assert result["rejected_outputs"][0]["provenance"]["candidate_hash"]
    assert result["rejected_outputs"][0]["provenance"]["request_hash"]
    assert result["execution_manifest"]["outcome_counts"] == {"rejected": 1}
    assert result["execution_manifest"]["records"][0]["reasons"]
    assert result["summary"]["task_outcome_counts"] == {"rejected": 1}


def test_ai_runner_abstains_when_no_model_is_configured() -> None:
    task = _ready_task()

    result = run_ai_task_plan(_plan(task))

    assert result["adapter_id"] == "abstain/no_model_configured"
    assert result["summary"]["accepted_finding_count"] == 0
    assert result["summary"]["abstention_count"] == 1
    assert result["abstentions"][0]["provenance"]["candidate_hash"]
    assert result["execution_manifest"]["outcome_counts"] == {"abstained": 1}
    assert result["execution_manifest"]["records"][0]["status"] == "abstain"


def test_ai_runner_records_adapter_errors_without_crashing_audit() -> None:
    class BrokenAdapter:
        adapter_id = "broken/test_adapter"

        def generate(self, _task):
            raise RuntimeError("endpoint unavailable")

    task = _ready_task()

    result = run_ai_task_plan(_plan(task), BrokenAdapter())

    assert result["summary"]["accepted_finding_count"] == 0
    assert result["summary"]["rejected_output_count"] == 1
    rejected = result["rejected_outputs"][0]
    assert rejected["reasons"] == ["adapter_error"]
    assert rejected["error"] == "endpoint unavailable"
    assert rejected["error_type"] == "RuntimeError"
    assert rejected["adapter_id"] == "broken/test_adapter"
    manifest_record = result["execution_manifest"]["records"][0]
    assert manifest_record["outcome"] == "adapter_error"
    assert "adapter_id=broken/test_adapter" in manifest_record["warnings"]
    assert "error_type=RuntimeError" in manifest_record["warnings"]


def test_ai_runner_skips_blocked_tasks_by_default() -> None:
    task = {
        **_ready_task(),
        "ready_for_ai": False,
        "blocked_reasons": ["missing_vlm_screenshot_input"],
    }

    result = run_ai_task_plan(_plan(task))

    assert result["summary"]["accepted_finding_count"] == 0
    assert result["summary"]["abstention_count"] == 0
    assert result["summary"]["skipped_task_count"] == 1
    assert result["skipped_tasks"][0]["reasons"] == ["missing_vlm_screenshot_input"]
    assert result["skipped_tasks"][0]["provenance"]["request_hash"]
    assert result["execution_manifest"]["outcome_counts"] == {"skipped": 1}
    assert result["execution_manifest"]["blocked_or_rejected_task_ids"] == [task["task_id"]]


def test_ai_runner_skips_benchmark_blocked_layers_before_adapter_call() -> None:
    class ShouldNotRunAdapter:
        adapter_id = "broken/should_not_run"

        def generate(self, _task):
            raise AssertionError("Adapter should not be called for benchmark-blocked layers.")

    task = {
        **_ready_task(),
        "processing_layers": {
            "retrieval_grounding": {"enabled": True},
            "judgement": {"layer": "nlp", "role": "nlp_judgement", "enabled": True},
        },
    }
    readiness = {
        "layers": {
            "rag_mapping": {"ready_for_scoring": True, "violations": []},
            "nlp_judgement": {
                "ready_for_scoring": False,
                "violations": ["benchmark below threshold"],
            },
        }
    }

    result = run_ai_task_plan(
        _plan(task),
        ShouldNotRunAdapter(),
        benchmark_readiness=readiness,
    )

    assert result["summary"]["accepted_finding_count"] == 0
    assert result["summary"]["skipped_task_count"] == 1
    assert result["summary"]["benchmark_blocked_task_count"] == 1
    assert result["execution_manifest"]["outcome_counts"] == {"skipped": 1}
    assert result["skipped_tasks"][0]["reasons"] == [
        "benchmark_layer_not_ready:nlp_judgement:benchmark below threshold"
    ]
    assert result["execution_manifest"]["records"][0]["warnings"] == [
        "benchmark_readiness_gate"
    ]


def test_ai_runner_can_force_blocked_task_execution_for_diagnostics() -> None:
    task = {
        **_ready_task(),
        "ready_for_ai": False,
        "blocked_reasons": ["diagnostic_only"],
    }

    result = run_ai_task_plan(
        _plan(task),
        config=AIExecutionConfig(execute_blocked_tasks=True),
    )

    assert result["summary"]["abstention_count"] == 1
    assert result["summary"]["skipped_task_count"] == 0


def test_ai_runner_stops_before_task_when_cancellation_is_requested() -> None:
    task = _ready_task()

    result = run_ai_task_plan(_plan(task), should_cancel=lambda: True)

    assert result["stopped_reason"] == "cancel_requested"
    assert result["summary"]["stopped_reason"] == "cancel_requested"
    assert result["attempted_task_count"] == 0
    assert result["remaining_task_count"] == 1
    assert result["summary"]["accepted_finding_count"] == 0
