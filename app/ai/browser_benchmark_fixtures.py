from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.ai.local_browser import LocalBrowserJudgementAdapter
from app.ai.provenance import build_ai_task_provenance, stable_json_hash
from app.ai.retrieval import build_task_retrieval_context
from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


BENCHMARK_ID = "local_browser_judgement_reviewed_regression_v1"


def _matrix_by_clause() -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("clause_id")): entry
        for entry in load_automation_matrix().get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _browser_clause_ids() -> tuple[str, ...]:
    return tuple(
        sorted(
            clause_id
            for clause_id, entry in _matrix_by_clause().items()
            if entry.get("primary_method") == "browser_automation"
        )
    )


BROWSER_JUDGEMENT_CLAUSE_IDS = _browser_clause_ids()


def _browser_value(
    clause_id: str,
    *,
    status: str,
    check_id: str,
) -> dict[str, Any]:
    return {
        "engine": "playwright-rendered-evidence",
        "check_id": check_id,
        "status": status,
        "page_url": f"https://fixture.example/{clause_id.lower()}",
        "viewport": {"name": "desktop", "width": 1366, "height": 768},
        "browser": "chromium",
        "related_gigw_clauses": [clause_id],
        "details": f"Synthetic rendered-browser {status} fixture for {clause_id}.",
    }


def _task_for_case(
    clause_id: str,
    *,
    case_kind: str,
    browser_status: str | None,
    check_id: str,
) -> dict[str, Any]:
    clause = get_clause_catalog().require(clause_id)
    matrix_entry = _matrix_by_clause().get(clause_id) or {}
    evidence_id = f"ev:browser:{clause_id.lower()}:{case_kind}"
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses: list[str] = []
    final_judgement_allowed = False
    if case_kind == "fail":
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
        final_judgement_allowed = True

    value = (
        _browser_value(clause_id, status=browser_status, check_id=check_id)
        if browser_status
        else {
            "engine": "playwright-rendered-evidence",
            "check_id": check_id,
            "status": "pass",
            "related_gigw_clauses": [clause_id],
        }
    )
    task = {
        "task_id": f"benchmark:local_browser:{clause_id}:{case_kind}",
        "clause_id": clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "official_statement": clause.statement,
        "evaluator_action": clause.evaluator_action,
        "reference": clause.gigw_reference,
        "guideline_version": clause.guideline_version,
        "catalog_record_hash": clause.catalog_record_hash,
        "severity": clause.severity.value,
        "primary_method": "browser_automation",
        "ai_roles": ["rag_mapping", "browser_judgement"],
        "processing_layers": {
            "retrieval_grounding": {"enabled": True, "layer": "rag"},
            "judgement": {"enabled": True, "layer": "browser_automation"},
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
                "evidence_type": "rendered_browser_signal",
                "source_layer": "reviewed_regression_fixture",
                "page_url": value.get("page_url") or f"https://fixture.example/{clause_id.lower()}",
                "key": check_id,
                "summary": f"Reviewed rendered-browser {value.get('status')} fixture for {clause_id}.",
                "value": value,
                "evidence_quality": "verified",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": final_judgement_allowed,
        "allowed_final_statuses": allowed_final_statuses,
        "allowed_output_statuses": allowed_output_statuses,
        "confidence_ceiling": float(matrix_entry.get("confidence_ceiling") or 0.88),
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [
            "Synthetic rendered-browser benchmark fixture for deterministic browser judgement mapping.",
        ],
    }
    task["retrieval_context"] = build_task_retrieval_context(task)
    return task


def _case(
    clause_id: str,
    *,
    case_kind: str,
    expected_status: str,
    browser_status: str | None,
    check_id: str,
) -> dict[str, Any]:
    task = _task_for_case(
        clause_id,
        case_kind=case_kind,
        browser_status=browser_status,
        check_id=check_id,
    )
    candidate = LocalBrowserJudgementAdapter().generate(task)
    expectation: dict[str, Any] = {
        "expected_valid": True,
        "expected_status": expected_status,
        "required_evidence_ids": [] if expected_status == "abstain" else task["evidence_ids"],
        "max_confidence": task["confidence_ceiling"],
        "reviewed_by": "local_browser_benchmark_fixture_review",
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
                {"clause_id": clause_id, "case_kind": case_kind, "check_id": check_id}
            ),
        },
        "review": {
            "reviewed_by": "local_browser_benchmark_fixture_review",
            "review_decision": "accepted",
            "review_note": (
                "Synthetic reviewed fixture for deterministic rendered-browser "
                "evidence mapping. It is not a public-site production accuracy benchmark."
            ),
        },
        "task": task,
        "candidate": candidate,
        "expectation": expectation,
    }


def build_local_browser_benchmark_cases() -> list[dict[str, Any]]:
    cases = [
        _case(
            clause_id,
            case_kind="fail",
            expected_status="fail",
            browser_status="violation",
            check_id=f"{clause_id.lower()}-rendered-check",
        )
        for clause_id in BROWSER_JUDGEMENT_CLAUSE_IDS
    ]
    if BROWSER_JUDGEMENT_CLAUSE_IDS:
        partial_clause = BROWSER_JUDGEMENT_CLAUSE_IDS[0]
        abstain_clause = BROWSER_JUDGEMENT_CLAUSE_IDS[min(1, len(BROWSER_JUDGEMENT_CLAUSE_IDS) - 1)]
        cases.extend(
            [
                _case(
                    partial_clause,
                    case_kind="partial",
                    expected_status="partial",
                    browser_status="warning",
                    check_id=f"{partial_clause.lower()}-rendered-warning",
                ),
                _case(
                    abstain_clause,
                    case_kind="abstain",
                    expected_status="abstain",
                    browser_status=None,
                    check_id=f"{abstain_clause.lower()}-rendered-pass",
                ),
            ]
        )
    return cases


def build_local_browser_benchmark_payload() -> dict[str, Any]:
    cases = build_local_browser_benchmark_cases()
    return {
        "schema_version": "1.0",
        "benchmark_id": BENCHMARK_ID,
        "benchmark_scope": "deterministic local rendered-browser evidence mapping",
        "case_count": len(cases),
        "browser_clause_count": len(BROWSER_JUDGEMENT_CLAUSE_IDS),
        "cases": cases,
        "scope_note": (
            "This corpus benchmarks deterministic mapping from rendered-browser evidence "
            "to GIGW browser-automation clauses. It does not certify full browser compliance."
        ),
    }


def write_local_browser_benchmark(output_path: Path) -> dict[str, Any]:
    payload = build_local_browser_benchmark_payload()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload
