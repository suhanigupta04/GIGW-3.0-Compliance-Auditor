from app.ai.provenance import build_ai_task_provenance, stable_json_hash


def _task() -> dict:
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
        "official_clause_context": {"statement": "Official statement fixture."},
        "automation_context": {"automation_strategy": "Use NLP."},
        "severity": "major",
        "primary_method": "nlp",
        "ai_roles": ["nlp_judgement"],
        "evidence_ids": ["ev_1"],
        "evidence_items": [{"evidence_id": "ev_1", "summary": "Evidence."}],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": False,
        "allowed_final_statuses": [],
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.7,
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [],
    }


def test_stable_json_hash_is_order_independent() -> None:
    assert stable_json_hash({"b": 2, "a": 1}) == stable_json_hash({"a": 1, "b": 2})


def test_ai_task_provenance_records_reproducible_hashes() -> None:
    provenance = build_ai_task_provenance(_task())

    assert provenance["schema_version"] == "1.0"
    assert provenance["task_id"] == "ai_task_q09"
    assert provenance["clause_id"] == "Q09"
    assert provenance["request_hash"]
    assert provenance["response_schema_hash"]
    assert provenance["evidence_packet_hash"]
    assert provenance["retrieval_context_hash"]
    assert provenance["catalog_record_hash"] == "hash"
    assert provenance["reference"] == "GIGW 3.0 Quality Guideline 9"
