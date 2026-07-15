from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.ai.local_accessibility import LocalAccessibilityMappingAdapter
from app.ai.provenance import build_ai_task_provenance, stable_json_hash
from app.ai.retrieval import build_task_retrieval_context
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


BENCHMARK_ID = "local_accessibility_mapping_reviewed_regression_v1"
ACCESSIBILITY_MAPPING_CLAUSE_IDS = (
    "Q19",
    "A07",
    "A08",
    "A11",
    "A14",
    "A18",
    "A36",
    "A45",
    "A48",
    "A49",
)


def _matrix_by_clause() -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("clause_id")): entry
        for entry in load_automation_matrix().get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _axe_value(
    clause_id: str,
    *,
    status: str,
    rule_id: str,
) -> dict[str, Any]:
    return {
        "engine": "axe-core",
        "rule_id": rule_id,
        "status": status,
        "impact": "serious" if status == "violation" else "moderate",
        "page_url": f"https://fixture.example/{clause_id.lower()}",
        "wcag_success_criteria": ["1.1.1"],
        "related_gigw_clauses": [clause_id],
        "help_url": f"https://dequeuniversity.com/rules/axe/{rule_id}",
        "nodes": [
            {
                "target": [f"#{clause_id.lower()}-fixture"],
                "failure_summary": f"Synthetic {status} fixture for {clause_id}.",
            }
        ],
    }


def _task_for_case(
    clause_id: str,
    *,
    case_kind: str,
    axe_status: str | None,
    rule_id: str,
) -> dict[str, Any]:
    clause = get_clause_catalog().require(clause_id)
    matrix_entry = _matrix_by_clause().get(clause_id) or {}
    evidence_id = f"ev:accessibility:{clause_id.lower()}:{case_kind}"
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses: list[str] = []
    final_judgement_allowed = False
    if case_kind == "fail":
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
        final_judgement_allowed = True

    value = (
        _axe_value(clause_id, status=axe_status, rule_id=rule_id)
        if axe_status
        else {
            "engine": "axe-core",
            "rule_id": rule_id,
            "status": "pass",
            "related_gigw_clauses": [clause_id],
        }
    )
    task = {
        "task_id": f"benchmark:local_accessibility:{clause_id}:{case_kind}",
        "clause_id": clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "official_statement": clause.statement,
        "evaluator_action": clause.evaluator_action,
        "reference": clause.gigw_reference,
        "guideline_version": clause.guideline_version,
        "catalog_record_hash": clause.catalog_record_hash,
        "severity": clause.severity.value,
        "primary_method": "accessibility_engine",
        "ai_roles": ["rag_mapping", "accessibility_mapping"],
        "processing_layers": {
            "retrieval_grounding": {"enabled": True, "layer": "rag"},
            "judgement": {"enabled": True, "layer": "accessibility_engine"},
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
                "evidence_type": "external_accessibility_rule",
                "source_layer": "reviewed_regression_fixture",
                "page_url": value.get("page_url") or f"https://fixture.example/{clause_id.lower()}",
                "key": rule_id,
                "summary": f"Reviewed axe-core {value.get('status')} fixture for {clause_id}.",
                "value": value,
                "evidence_quality": "verified",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": final_judgement_allowed,
        "allowed_final_statuses": allowed_final_statuses,
        "allowed_output_statuses": allowed_output_statuses,
        "confidence_ceiling": 0.95,
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [
            "Synthetic axe-core benchmark fixture for deterministic accessibility mapping.",
        ],
    }
    task["retrieval_context"] = build_task_retrieval_context(task)
    return task


def _case(
    clause_id: str,
    *,
    case_kind: str,
    expected_status: str,
    axe_status: str | None,
    rule_id: str,
) -> dict[str, Any]:
    task = _task_for_case(
        clause_id,
        case_kind=case_kind,
        axe_status=axe_status,
        rule_id=rule_id,
    )
    candidate = LocalAccessibilityMappingAdapter().generate(task)
    expectation: dict[str, Any] = {
        "expected_valid": True,
        "expected_status": expected_status,
        "required_evidence_ids": [] if expected_status == "abstain" else task["evidence_ids"],
        "max_confidence": task["confidence_ceiling"],
        "reviewed_by": "local_accessibility_benchmark_fixture_review",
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
                {"clause_id": clause_id, "case_kind": case_kind, "rule_id": rule_id}
            ),
        },
        "review": {
            "reviewed_by": "local_accessibility_benchmark_fixture_review",
            "review_decision": "accepted",
            "review_note": (
                "Synthetic reviewed fixture for deterministic axe/WCAG-to-GIGW "
                "accessibility mapping. It is not a public-site production accuracy benchmark."
            ),
        },
        "task": task,
        "candidate": candidate,
        "expectation": expectation,
    }


def build_local_accessibility_benchmark_cases() -> list[dict[str, Any]]:
    cases = [
        _case(
            clause_id,
            case_kind="fail",
            expected_status="fail",
            axe_status="violation",
            rule_id=f"{clause_id.lower()}-rule",
        )
        for clause_id in ACCESSIBILITY_MAPPING_CLAUSE_IDS
    ]
    cases.extend(
        [
            _case(
                "A07",
                case_kind="partial",
                expected_status="partial",
                axe_status="incomplete",
                rule_id="aria-valid-attr",
            ),
            _case(
                "A49",
                case_kind="abstain",
                expected_status="abstain",
                axe_status=None,
                rule_id="aria-allowed-attr",
            ),
        ]
    )
    return cases


def build_local_accessibility_benchmark_payload() -> dict[str, Any]:
    cases = build_local_accessibility_benchmark_cases()
    return {
        "schema_version": "1.0",
        "benchmark_id": BENCHMARK_ID,
        "benchmark_scope": "deterministic local accessibility engine mapping",
        "case_count": len(cases),
        "cases": cases,
        "scope_note": (
            "This corpus benchmarks deterministic axe/WCAG-to-GIGW accessibility mapping. "
            "It does not certify full WCAG/GIGW accessibility compliance."
        ),
    }


def write_local_accessibility_benchmark(output_path: Path) -> dict[str, Any]:
    payload = build_local_accessibility_benchmark_payload()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload
