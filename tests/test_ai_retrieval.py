from app.ai.retrieval import build_task_retrieval_context
from app.knowledge.clauses_loader import get_clause_catalog


def _task() -> dict:
    clause = get_clause_catalog().require("Q09")
    return {
        "task_id": "ai_task_q09",
        "clause_id": "Q09",
        "domain": clause.domain.value,
        "title": clause.title,
        "official_statement": clause.statement,
        "evaluator_action": clause.evaluator_action,
        "reference": clause.gigw_reference,
        "official_clause_context": {
            "statement": clause.statement,
            "developer_action": clause.developer_action,
            "catalog_record_hash": clause.catalog_record_hash,
        },
        "automation_context": {
            "automation_strategy": "Use NLP over bounded public evidence.",
            "evidence_channels": ["public_crawl", "rendered_text"],
        },
        "evidence_items": [
            {
                "evidence_id": "ev_1",
                "summary": "The crawled website includes an About section and department profile text.",
                "value": "About the department, citizen services and contact details.",
            }
        ],
    }


def test_task_retrieval_context_returns_exact_primary_catalog_record() -> None:
    clause = get_clause_catalog().require("Q09")

    context = build_task_retrieval_context(_task(), top_k=3)

    assert context["schema_version"] == "1.0"
    assert context["target_clause_id"] == "Q09"
    assert context["primary_clause"]["clause_id"] == "Q09"
    assert context["primary_clause"]["statement"] == clause.statement
    assert context["primary_clause"]["gigw_reference"] == clause.gigw_reference
    assert context["primary_clause"]["catalog_record_hash"] == clause.catalog_record_hash
    assert "official local GIGW catalog" in context["retrieval_policy"]


def test_task_retrieval_context_related_records_are_catalog_grounded() -> None:
    catalog_ids = {clause.clause_id for clause in get_clause_catalog().all()}

    context = build_task_retrieval_context(_task(), top_k=5)

    assert len(context["related_clauses"]) <= 5
    assert context["related_clauses"]
    for record in context["related_clauses"]:
        assert record["clause_id"] in catalog_ids
        assert record["clause_id"] != "Q09"
        assert record["gigw_reference"].startswith("GIGW 3.0")
        assert record["catalog_record_hash"]
        assert record["mapping_basis"] == "deterministic_catalog_token_overlap"


def test_task_retrieval_context_uses_only_requested_top_k_related_records() -> None:
    context = build_task_retrieval_context(_task(), top_k=2)

    assert len(context["related_clauses"]) == 2
