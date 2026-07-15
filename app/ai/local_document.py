from __future__ import annotations

from dataclasses import dataclass
from typing import Any


MAX_CONFIDENCE = 0.86
PARTIAL_CONFIDENCE = 0.64
FAIL_STATUSES = {"fail", "failed", "invalid", "expired", "missing", "violation", "not_found"}
PARTIAL_STATUSES = {
    "available",
    "extracted",
    "verified",
    "partial",
    "needs_review",
    "uploaded",
    "fetched",
}


def _actionable_document_items(task: dict[str, Any]) -> list[dict[str, Any]]:
    allowed_ids = {str(evidence_id) for evidence_id in task.get("evidence_ids") or []}
    items: list[dict[str, Any]] = []
    for item in task.get("evidence_items") or []:
        if not isinstance(item, dict) or not item.get("evidence_id"):
            continue
        if allowed_ids and str(item["evidence_id"]) not in allowed_ids:
            continue
        value = item.get("value") if isinstance(item.get("value"), dict) else {}
        status = str(value.get("status") or item.get("status") or "").strip().lower()
        if status not in FAIL_STATUSES | PARTIAL_STATUSES:
            continue
        items.append({**item, "_document_status": status, "_document_value": value})
    return items


def _confidence(task: dict[str, Any], *, status: str) -> float:
    ceiling = float(task.get("confidence_ceiling") or 0.0)
    if ceiling <= 0:
        return 0.0
    base = MAX_CONFIDENCE if status == "fail" else PARTIAL_CONFIDENCE
    return round(min(ceiling, base), 4)


def _status_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "fail": sum(1 for item in items if item.get("_document_status") in FAIL_STATUSES),
        "partial": sum(1 for item in items if item.get("_document_status") in PARTIAL_STATUSES),
    }


def _evidence_names(items: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for item in items:
        value = item.get("_document_value") or {}
        name = (
            value.get("document_id")
            or value.get("proof_type")
            or value.get("check_id")
            or item.get("key")
        )
        if name:
            names.append(str(name))
    return sorted(dict.fromkeys(names))


@dataclass(frozen=True)
class LocalDocumentJudgementAdapter:
    """Deterministic mapper for document/backend evidence tasks."""

    adapter_id: str = "local_document/backend_document_mapping"
    model_name: str = "local_document_backend_document_mapping_v1"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        roles = set(task.get("ai_roles") or [])
        if task.get("primary_method") != "backend_audit" and "document_judgement" not in roles:
            return self._abstain(task, "Task is not a document/backend-evidence judgement task.")

        items = _actionable_document_items(task)
        if not items:
            return self._abstain(task, "No actionable document or backend evidence was present.")

        counts = _status_counts(items)
        allowed_statuses = set(task.get("allowed_output_statuses") or [])
        allowed_final_statuses = set(task.get("allowed_final_statuses") or [])
        if (
            counts["fail"]
            and "fail" in allowed_statuses
            and "fail" in allowed_final_statuses
            and task.get("final_judgement_allowed") is True
        ):
            status = "fail"
        elif "partial" in allowed_statuses:
            status = "partial"
        else:
            return self._abstain(task, "Task does not allow document judgement output for available evidence.")

        confidence = _confidence(task, status=status)
        if confidence <= 0:
            return self._abstain(task, "Task confidence ceiling does not allow document judgement output.")

        cited_ids = [str(item["evidence_id"]) for item in items]
        evidence_names = _evidence_names(items)
        evidence_text = ", ".join(evidence_names) if evidence_names else "document/backend evidence"
        if status == "fail":
            reasoning = (
                f"Document/backend evidence contains {counts['fail']} failing signal(s) "
                f"mapped to this GIGW clause: {evidence_text}. Final fail is emitted only "
                "because the task explicitly permits final document judgement."
            )
            action = "Correct or upload valid backend/document evidence and rerun the audit."
        else:
            reasoning = (
                f"Document/backend evidence contains {counts['partial']} usable evidence item(s) "
                f"for this GIGW clause: {evidence_text}. This is a bounded evidence-backed "
                "observation, not a full backend compliance conclusion."
            )
            action = "Review the cited document/backend evidence before using it for final scoring."

        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": status,
            "confidence": confidence,
            "reference": task.get("reference"),
            "evidence_ids": cited_ids,
            "reasoning_summary": reasoning,
            "recommended_action": action,
            "model_name": self.model_name,
            "adapter_id": self.adapter_id,
        }

    def _abstain(self, task: dict[str, Any], reason: str) -> dict[str, Any]:
        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": "abstain",
            "confidence": 0.0,
            "reference": task.get("reference"),
            "evidence_ids": [],
            "reasoning_summary": reason,
            "model_name": self.model_name,
            "adapter_id": self.adapter_id,
        }
