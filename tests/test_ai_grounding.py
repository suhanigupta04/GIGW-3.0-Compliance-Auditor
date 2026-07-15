import pytest

from app.ai.grounding import build_ai_audit_tasks
from app.ai.validator import candidate_to_finding, validate_ai_candidate
from app.knowledge.clauses_loader import get_clause_catalog


def _task() -> dict:
    clause = get_clause_catalog().require("Q09")
    plan = {
        "clauses": [
            {
                "clause_id": clause.clause_id,
                "domain": clause.domain.value,
                "title": clause.title,
                "official_statement": clause.statement,
                "evaluator_action": clause.evaluator_action,
                "reference": clause.gigw_reference,
                "guideline_version": clause.guideline_version,
                "catalog_record_hash": clause.catalog_record_hash,
                "primary_method": "nlp",
                "evidence_ids": ["ev_text_1"],
                "execution_allowed": True,
                "final_judgement_allowed": False,
                "allowed_final_statuses": [],
                "confidence_ceiling": 0.72,
                "limitations": ["Synthetic fixture covers bounded NLP judgement only."],
            }
        ]
    }
    graph = {
        "evidence_items": [
            {
                "evidence_id": "ev_text_1",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/",
                "key": "visible_text_sample",
                "summary": "Visible text contains citizen-facing service content.",
                "value": "Citizen services, schemes, contact information, and department updates.",
                "confidence": 1.0,
                "evidence_quality": "verified",
                "collected_at": "2026-06-17T00:00:00+00:00",
            }
        ]
    }
    matrix = {
        "entries": [
            {
                "clause_id": "Q09",
                "primary_method": "nlp",
                "ai_roles": ["nlp_judgement", "rag_mapping", "confidence_scoring"],
                "implementation_status": "partially_implemented",
                "public_testability": "public",
                "best_possible_automation": "ai_assisted",
                "supporting_tools": ["crawler", "nlp"],
                "required_evidence": ["about_page_text"],
                "evidence_channels": ["public_crawl", "rendered_text"],
                "automation_strategy": "Use NLP over bounded public evidence.",
                "human_review_policy": "Review before final judgement.",
                "page_level_mapping": "page_level",
                "false_positive_risks": ["About link text may be ambiguous."],
                "notes": "Fixture matrix entry.",
            }
        ]
    }
    ai_plan = build_ai_audit_tasks(
        {"requested_url": "https://example.gov.in/"},
        plan,
        graph,
        matrix,
    ).to_dict()
    assert ai_plan["task_count"] == 1
    return ai_plan["tasks"][0]


def _visual_task() -> dict:
    task = _task()
    task.update(
        {
            "task_id": "ai_task_q01_visual",
            "clause_id": "Q01",
            "domain": "quality",
            "title": "Government emblem/logo prominently displayed",
            "reference": "GIGW 3.0 Quality Guideline 1",
            "primary_method": "vlm",
            "ai_roles": ["vlm_judgement", "rag_mapping"],
            "visual_inputs": [
                {
                    "input_id": "vlm_input_001",
                    "page_url": "https://example.gov.in/",
                    "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                    "viewport_name": "desktop",
                    "viewport": {"width": 1366, "height": 768},
                    "status": "ready_for_vlm",
                }
            ],
        }
    )
    return task


def test_ai_task_builder_uses_official_clause_and_evidence_packet() -> None:
    task = _task()
    clause = get_clause_catalog().require("Q09")

    assert task["ready_for_ai"] is True
    assert task["official_statement"] == clause.statement
    assert task["reference"] == clause.gigw_reference
    assert task["official_clause_context"]["statement"] == clause.statement
    assert task["official_clause_context"]["developer_action"] == clause.developer_action
    assert task["official_clause_context"]["catalog_record_hash"] == clause.catalog_record_hash
    assert task["automation_context"]["automation_strategy"] == "Use NLP over bounded public evidence."
    assert task["automation_context"]["evidence_channels"] == ["public_crawl", "rendered_text"]
    assert task["retrieval_context"]["primary_clause"]["clause_id"] == "Q09"
    assert task["retrieval_context"]["primary_clause"]["statement"] == clause.statement
    assert task["retrieval_context"]["primary_clause"]["catalog_record_hash"] == clause.catalog_record_hash
    assert "official local GIGW catalog" in task["retrieval_context"]["retrieval_policy"]
    assert task["processing_layers"]["retrieval_grounding"]["layer"] == "rag"
    assert task["processing_layers"]["retrieval_grounding"]["enabled"] is True
    assert task["processing_layers"]["judgement"]["layer"] == "nlp"
    assert task["processing_layers"]["judgement"]["enabled"] is True
    assert task["processing_layers"]["confidence"]["enabled"] is True
    assert task["judgement_rubric"]["judgement_layer"] == "nlp"
    assert task["evidence_ids"] == ["ev_text_1"]
    assert task["evidence_items"][0]["page_url"] == "https://example.gov.in/"
    assert task["allowed_output_statuses"] == ["abstain", "partial"]
    assert task["output_contract"]["citation_policy"].startswith("Every non-abstain")


def test_ai_task_builder_links_vlm_inputs_to_screenshot_evidence() -> None:
    clause = get_clause_catalog().require("Q01")
    plan = {
        "clauses": [
            {
                "clause_id": "Q01",
                "domain": clause.domain.value,
                "title": clause.title,
                "official_statement": clause.statement,
                "evaluator_action": clause.evaluator_action,
                "reference": clause.gigw_reference,
                "guideline_version": clause.guideline_version,
                "catalog_record_hash": clause.catalog_record_hash,
                "primary_method": "vlm",
                "evidence_ids": [],
                "execution_allowed": True,
                "final_judgement_allowed": False,
                "allowed_final_statuses": [],
                "confidence_ceiling": 0.68,
            }
        ]
    }
    graph = {
        "evidence_items": [
            {
                "evidence_id": "ev_screenshot_home",
                "evidence_type": "screenshot",
                "source_layer": "browser",
                "page_url": "https://example.gov.in/",
                "key": "render.screenshot",
                "value": "data/audit_artifacts/run/screenshots/home.png",
                "confidence": 0.95,
                "evidence_quality": "verified",
                "collected_at": "2026-06-17T00:00:00+00:00",
                "summary": "Rendered screenshot is available for visual checks.",
            }
        ]
    }
    matrix = {
        "entries": [
            {
                "clause_id": "Q01",
                "primary_method": "vlm",
                "ai_roles": ["vlm_judgement", "rag_mapping", "confidence_scoring"],
                "implementation_status": "partially_implemented",
                "public_testability": "public",
                "best_possible_automation": "ai_assisted",
                "supporting_tools": ["playwright_screenshot", "vlm"],
                "required_evidence": ["homepage rendered screenshot"],
                "evidence_channels": ["screenshot", "visual_model_output"],
                "automation_strategy": "Use bounded VLM review over rendered screenshot evidence.",
                "human_review_policy": "Review before final judgement.",
                "page_level_mapping": "page_level",
                "false_positive_risks": [],
            }
        ]
    }
    audit_result = {
        "vlm_screenshot_manifest": {
            "screenshot_inputs": [
                {
                    "input_id": "vlm_input_001",
                    "page_url": "https://example.gov.in/",
                    "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                    "viewport_name": "desktop",
                    "viewport": {"width": 1366, "height": 768},
                    "visual_clause_targets": [{"clause_id": "Q01"}],
                    "status": "ready_for_vlm",
                }
            ]
        }
    }

    task = build_ai_audit_tasks(audit_result, plan, graph, matrix).to_dict()["tasks"][0]

    assert task["ready_for_ai"] is True
    assert task["blocked_reasons"] == []
    assert task["evidence_ids"] == ["ev_screenshot_home"]
    assert task["evidence_items"][0]["evidence_type"] == "screenshot"
    assert task["processing_layers"]["judgement"]["layer"] == "vlm"
    assert task["processing_layers"]["judgement"]["enabled"] is True
    assert task["judgement_rubric"]["rubric_id"] == "q01_government_visual_identity_v1"
    assert "Homepage government emblem/logo" in task["judgement_rubric"]["clause_scope"]
    assert task["visual_inputs"][0]["evidence_ids"] == ["ev_screenshot_home"]
    assert "visual_input_ids" in task["output_contract"]["required_fields"]


def test_ai_validator_accepts_bounded_evidence_cited_observation() -> None:
    task = _task()
    candidate = {
        "task_id": task["task_id"],
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.7,
        "reference": task["reference"],
        "evidence_ids": ["ev_text_1"],
        "reasoning_summary": "The page has public service text, but this fixture cannot judge the full clause.",
    }

    result = validate_ai_candidate(candidate, task)
    finding = candidate_to_finding(candidate, task)

    assert result.valid is True
    assert finding["clause_id"] == "Q09"
    assert finding["status"] == "partial"
    assert finding["method"] == "nlp"
    assert finding["evidence_locations"][0]["evidence_id"] == "ev_text_1"


def test_ai_validator_rejects_uncited_or_invented_evidence() -> None:
    task = _task()
    candidate = {
        "task_id": task["task_id"],
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.5,
        "reference": task["reference"],
        "evidence_ids": ["ev_not_in_task"],
        "reasoning_summary": "Invented citation should be rejected.",
    }

    result = validate_ai_candidate(candidate, task)

    assert result.valid is False
    assert any("not in the task" in error for error in result.errors)


def test_ai_validator_rejects_unsafe_final_status_and_overconfidence() -> None:
    task = _task()
    candidate = {
        "task_id": task["task_id"],
        "clause_id": "Q09",
        "status": "pass",
        "confidence": 0.95,
        "reference": task["reference"],
        "evidence_ids": ["ev_text_1"],
        "reasoning_summary": "The task is not allowed to make final pass judgements.",
    }

    result = validate_ai_candidate(candidate, task)

    assert result.valid is False
    assert "confidence exceeds the task confidence ceiling." in result.errors
    assert any("status 'pass' is not allowed" in error for error in result.errors)


def test_ai_validator_accepts_abstention_but_does_not_convert_it_to_finding() -> None:
    task = _task()
    candidate = {
        "task_id": task["task_id"],
        "clause_id": "Q09",
        "status": "abstain",
        "confidence": 0.0,
        "reference": task["reference"],
        "evidence_ids": [],
        "reasoning_summary": "Insufficient evidence.",
    }

    result = validate_ai_candidate(candidate, task)

    assert result.valid is True
    with pytest.raises(ValueError, match="Abstain outputs"):
        candidate_to_finding(candidate, task)


def test_ai_validator_requires_visual_input_citation_for_visual_observation() -> None:
    task = _visual_task()
    candidate = {
        "task_id": task["task_id"],
        "clause_id": "Q01",
        "status": "partial",
        "confidence": 0.5,
        "reference": task["reference"],
        "evidence_ids": ["ev_text_1"],
        "visual_input_ids": [],
        "reasoning_summary": "Screenshot was not cited.",
    }

    result = validate_ai_candidate(candidate, task)

    assert result.valid is False
    assert "partial visual AI observation must cite at least one task visual_input_id." in result.errors


def test_ai_validator_accepts_visual_observation_with_task_screenshot_citation() -> None:
    task = _visual_task()
    candidate = {
        "task_id": task["task_id"],
        "clause_id": "Q01",
        "status": "partial",
        "confidence": 0.5,
        "reference": task["reference"],
        "evidence_ids": ["ev_text_1"],
        "visual_input_ids": ["vlm_input_001"],
        "reasoning_summary": "Bounded visual observation cites the provided homepage screenshot input.",
    }

    result = validate_ai_candidate(candidate, task)
    finding = candidate_to_finding(candidate, task)

    assert result.valid is True
    assert finding["metadata"]["visual_input_ids"] == ["vlm_input_001"]
    assert any(
        location.get("evidence_type") == "vlm_screenshot_input"
        and location.get("visual_input_id") == "vlm_input_001"
        for location in finding["evidence_locations"]
    )
