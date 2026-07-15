from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.ai.local_document import LocalDocumentJudgementAdapter
from app.ai.provenance import build_ai_task_provenance, stable_json_hash
from app.ai.retrieval import build_task_retrieval_context
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


BENCHMARK_ID = "local_document_judgement_reviewed_regression_v1"


def _matrix_by_clause() -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("clause_id")): entry
        for entry in load_automation_matrix().get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _document_clause_ids() -> tuple[str, ...]:
    return tuple(
        sorted(
            clause_id
            for clause_id, entry in _matrix_by_clause().items()
            if entry.get("primary_method") == "backend_audit"
        )
    )


DOCUMENT_JUDGEMENT_CLAUSE_IDS = _document_clause_ids()


def _document_value(
    clause_id: str,
    *,
    status: str,
    proof_type: str,
) -> dict[str, Any]:
    return {
        "engine": "document-backend-evidence",
        "document_id": f"{clause_id.lower()}-{proof_type}",
        "proof_type": proof_type,
        "status": status,
        "source": "reviewed_backend_document_fixture",
        "related_gigw_clauses": [clause_id],
        "text_sample": f"Synthetic {status} backend/document proof fixture for {clause_id}.",
    }


def _task_for_case(
    clause_id: str,
    *,
    case_kind: str,
    document_status: str | None,
    proof_type: str,
) -> dict[str, Any]:
    clause = get_clause_catalog().require(clause_id)
    matrix_entry = _matrix_by_clause().get(clause_id) or {}
    evidence_id = f"ev:document:{clause_id.lower()}:{case_kind}"
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses: list[str] = []
    final_judgement_allowed = False
    if case_kind == "fail":
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
        final_judgement_allowed = True

    value = (
        _document_value(clause_id, status=document_status, proof_type=proof_type)
        if document_status
        else {
            "engine": "document-backend-evidence",
            "proof_type": proof_type,
            "status": "unavailable",
            "related_gigw_clauses": [clause_id],
        }
    )
    task = {
        "task_id": f"benchmark:local_document:{clause_id}:{case_kind}",
        "clause_id": clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "official_statement": clause.statement,
        "evaluator_action": clause.evaluator_action,
        "reference": clause.gigw_reference,
        "guideline_version": clause.guideline_version,
        "catalog_record_hash": clause.catalog_record_hash,
        "severity": clause.severity.value,
        "primary_method": "backend_audit",
        "ai_roles": ["rag_mapping", "document_judgement"],
        "processing_layers": {
            "retrieval_grounding": {"enabled": True, "layer": "rag"},
            "judgement": {"enabled": True, "layer": "backend_audit"},
        },
        "automation_context": {
            "primary_method": matrix_entry.get("primary_method"),
            "implementation_status": matrix_entry.get("implementation_status"),
            "confidence_ceiling": matrix_entry.get("confidence_ceiling"),
        },
        "evidence_ids": [evidence_id],
        "evidence_items": [
            {
                "evidence_id": evidence_id,
                "evidence_type": "backend_document_evidence",
                "source_layer": "reviewed_regression_fixture",
                "page_url": None,
                "key": proof_type,
                "summary": f"Reviewed document/backend {value.get('status')} fixture for {clause_id}.",
                "value": value,
                "evidence_quality": "verified",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": final_judgement_allowed,
        "allowed_final_statuses": allowed_final_statuses,
        "allowed_output_statuses": allowed_output_statuses,
        "confidence_ceiling": float(matrix_entry.get("confidence_ceiling") or 0.86),
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [
            "Synthetic backend/document benchmark fixture for deterministic document judgement mapping.",
        ],
    }
    task["retrieval_context"] = build_task_retrieval_context(task)
    return task


def _case(
    clause_id: str,
    *,
    case_kind: str,
    expected_status: str,
    document_status: str | None,
    proof_type: str,
) -> dict[str, Any]:
    task = _task_for_case(
        clause_id,
        case_kind=case_kind,
        document_status=document_status,
        proof_type=proof_type,
    )
    candidate = LocalDocumentJudgementAdapter().generate(task)
    expectation: dict[str, Any] = {
        "expected_valid": True,
        "expected_status": expected_status,
        "required_evidence_ids": [] if expected_status == "abstain" else task["evidence_ids"],
        "max_confidence": task["confidence_ceiling"],
        "reviewed_by": "local_document_benchmark_fixture_review",
    }
    if expected_status in {"fail", "partial"}:
        expectation["min_confidence"] = 0.6
    return {
        "case_id": f"reviewed:{task['task_id']}",
        "review_status": "reviewed",
        "source": {
            "case_source_type": "reviewed_regression_fixture",
            "clause_id": clause_id,
            "task_packet_hash": build_ai_task_provenance(task)["request_hash"],
            "fixture_hash": stable_json_hash(
                {"clause_id": clause_id, "case_kind": case_kind, "proof_type": proof_type}
            ),
        },
        "review": {
            "reviewed_by": "local_document_benchmark_fixture_review",
            "review_decision": "accepted",
            "review_note": (
                "Synthetic reviewed fixture for deterministic document/backend evidence "
                "mapping. It is not a public-site production accuracy benchmark."
            ),
        },
        "task": task,
        "candidate": candidate,
        "expectation": expectation,
    }


def build_local_document_benchmark_cases() -> list[dict[str, Any]]:
    cases = [
        _case(
            clause_id,
            case_kind="fail",
            expected_status="fail",
            document_status="invalid",
            proof_type=f"{clause_id.lower()}-proof",
        )
        for clause_id in DOCUMENT_JUDGEMENT_CLAUSE_IDS
    ]
    if DOCUMENT_JUDGEMENT_CLAUSE_IDS:
        partial_clause = DOCUMENT_JUDGEMENT_CLAUSE_IDS[0]
        abstain_clause = DOCUMENT_JUDGEMENT_CLAUSE_IDS[min(1, len(DOCUMENT_JUDGEMENT_CLAUSE_IDS) - 1)]
        cases.extend(
            [
                _case(
                    partial_clause,
                    case_kind="partial",
                    expected_status="partial",
                    document_status="verified",
                    proof_type=f"{partial_clause.lower()}-reviewed-proof",
                ),
                _case(
                    abstain_clause,
                    case_kind="abstain",
                    expected_status="abstain",
                    document_status=None,
                    proof_type=f"{abstain_clause.lower()}-unavailable-proof",
                ),
            ]
        )
    return cases


def build_local_document_benchmark_payload() -> dict[str, Any]:
    cases = build_local_document_benchmark_cases()
    return {
        "schema_version": "1.0",
        "benchmark_id": BENCHMARK_ID,
        "benchmark_scope": "deterministic local backend/document evidence mapping",
        "case_count": len(cases),
        "document_clause_count": len(DOCUMENT_JUDGEMENT_CLAUSE_IDS),
        "cases": cases,
        "scope_note": (
            "This corpus benchmarks deterministic mapping from backend/document evidence "
            "to GIGW backend-audit clauses. It does not certify backend compliance."
        ),
    }


def write_local_document_benchmark(output_path: Path) -> dict[str, Any]:
    payload = build_local_document_benchmark_payload()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload
