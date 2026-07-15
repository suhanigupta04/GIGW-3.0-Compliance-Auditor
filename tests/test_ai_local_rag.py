from __future__ import annotations

from app.ai.local_rag import LocalRAGBoundedAdapter
from app.ai.runner import run_ai_task_plan
from app.ai.validator import validate_ai_candidate
from app.knowledge.clauses_loader import get_clause_catalog


def _task(**overrides: object) -> dict:
    clause = get_clause_catalog().require("Q09")
    task = {
        "task_id": "ai_task_q09_rag",
        "clause_id": clause.clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "official_statement": clause.statement,
        "evaluator_action": clause.evaluator_action,
        "reference": clause.gigw_reference,
        "guideline_version": clause.guideline_version,
        "catalog_record_hash": clause.catalog_record_hash,
        "severity": "medium",
        "primary_method": "nlp",
        "ai_roles": ["nlp_judgement"],
        "official_clause_context": {
            "statement": clause.statement,
            "developer_action": clause.developer_action,
            "catalog_record_hash": clause.catalog_record_hash,
        },
        "automation_context": {
            "automation_strategy": "Use bounded NLP over public crawl evidence.",
            "evidence_channels": ["public_crawl", "rendered_text"],
        },
        "evidence_ids": ["ev:about"],
        "evidence_items": [
            {
                "evidence_id": "ev:about",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/about",
                "key": "visible_text_sample",
                "summary": "About Us page text.",
                "value": (
                    "About Us page describes the department mission, citizen services, "
                    "schemes, mandate, objectives, and public functions."
                ),
                "evidence_quality": "verified",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": False,
        "allowed_final_statuses": [],
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.65,
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [],
    }
    task.update(overrides)
    return task


def test_local_rag_adapter_emits_valid_catalog_grounded_candidate() -> None:
    task = _task()
    candidate = LocalRAGBoundedAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "partial"
    assert candidate["model_name"] == "local_rag_catalog_grounded_text_signal_v1"
    assert candidate["retrieved_primary_clause_id"] == "Q09"
    assert candidate["retrieval_context_hash"]
    assert "RAG-grounded against the official local GIGW catalog record Q09" in candidate["reasoning_summary"]
    assert validation.valid is True


def test_local_rag_adapter_abstains_when_task_catalog_hash_mismatches() -> None:
    task = _task(catalog_record_hash="wrong-hash")
    candidate = LocalRAGBoundedAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "abstain"
    assert candidate["evidence_ids"] == []
    assert "catalog hash did not match" in candidate["reasoning_summary"]
    assert validation.valid is True


def test_local_rag_adapter_uses_embedded_task_retrieval_context() -> None:
    task = _task(
        retrieval_context={
            "schema_version": "1.0",
            "target_clause_id": "Q09",
            "primary_clause": {
                "clause_id": "Q09",
                "gigw_reference": "GIGW 3.0 Quality Guideline 9",
                "catalog_record_hash": "wrong-embedded-hash",
            },
            "related_clauses": [],
            "retrieval_policy": "Embedded context must be used.",
        }
    )

    candidate = LocalRAGBoundedAdapter().generate(task)

    assert candidate["status"] == "abstain"
    assert "catalog hash did not match" in candidate["reasoning_summary"]


def test_local_rag_adapter_preserves_local_nlp_abstention_after_grounding() -> None:
    task = _task(
        evidence_items=[
            {
                "evidence_id": "ev:about",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/",
                "key": "visible_text_sample",
                "summary": "Generic homepage text.",
                "value": "Welcome to the official public portal. Latest updates are available.",
                "evidence_quality": "verified",
            }
        ]
    )
    candidate = LocalRAGBoundedAdapter().generate(task)

    assert candidate["status"] == "abstain"
    assert "RAG grounding succeeded" in candidate["reasoning_summary"]
    assert "bounded local NLP signal abstained" in candidate["reasoning_summary"]


def test_local_rag_adapter_integrates_with_ai_runner() -> None:
    task = _task()
    plan = {
        "schema_version": "1.0",
        "task_count": 1,
        "ready_task_count": 1,
        "blocked_task_count": 0,
        "tasks": [task],
        "summary": {},
    }

    result = run_ai_task_plan(plan, LocalRAGBoundedAdapter())

    assert result["adapter_id"] == "local_rag/catalog_grounded_text_signal"
    assert result["summary"]["accepted_finding_count"] == 1
    assert result["accepted_findings"][0]["metadata"]["model_name"] == (
        "local_rag_catalog_grounded_text_signal_v1"
    )
