from __future__ import annotations

from dataclasses import dataclass
from typing import Any


MAX_CONFIDENCE = 0.95
PARTIAL_CONFIDENCE = 0.65


def _actionable_accessibility_items(task: dict[str, Any]) -> list[dict[str, Any]]:
    allowed_ids = {str(evidence_id) for evidence_id in task.get("evidence_ids") or []}
    items: list[dict[str, Any]] = []
    for item in task.get("evidence_items") or []:
        if not isinstance(item, dict) or not item.get("evidence_id"):
            continue
        if allowed_ids and str(item.get("evidence_id")) not in allowed_ids:
            continue
        value = item.get("value") if isinstance(item.get("value"), dict) else {}
        status = str(value.get("status") or item.get("status") or "").lower()
        if status not in {"violation", "incomplete"}:
            continue
        items.append({**item, "_axe_status": status, "_axe_value": value})
    return items


def _status_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "violation": sum(1 for item in items if item.get("_axe_status") == "violation"),
        "incomplete": sum(1 for item in items if item.get("_axe_status") == "incomplete"),
    }


def _rule_ids(items: list[dict[str, Any]]) -> list[str]:
    rule_ids: list[str] = []
    for item in items:
        value = item.get("_axe_value") or {}
        rule_id = value.get("rule_id") or item.get("key")
        if rule_id:
            rule_ids.append(str(rule_id))
    return sorted(dict.fromkeys(rule_ids))


def _confidence(task: dict[str, Any], *, status: str) -> float:
    ceiling = float(task.get("confidence_ceiling") or 0.0)
    if ceiling <= 0:
        return 0.0
    base = MAX_CONFIDENCE if status == "fail" else PARTIAL_CONFIDENCE
    return round(min(ceiling, base), 4)


@dataclass(frozen=True)
class LocalAccessibilityMappingAdapter:
    """Deterministic axe/WCAG-to-GIGW accessibility mapping adapter."""

    adapter_id: str = "local_accessibility/axe_wcag_mapping"
    model_name: str = "local_accessibility_axe_wcag_mapping_v1"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        if task.get("primary_method") != "accessibility_engine" and "accessibility_mapping" not in set(
            task.get("ai_roles") or []
        ):
            return self._abstain(task, "Task is not an accessibility mapping task.")

        items = _actionable_accessibility_items(task)
        if not items:
            return self._abstain(task, "No actionable axe-core violation or incomplete evidence was present.")

        counts = _status_counts(items)
        allowed_statuses = set(task.get("allowed_output_statuses") or [])
        allowed_final_statuses = set(task.get("allowed_final_statuses") or [])
        if (
            counts["violation"]
            and "fail" in allowed_statuses
            and "fail" in allowed_final_statuses
            and task.get("final_judgement_allowed") is True
        ):
            status = "fail"
        elif "partial" in allowed_statuses:
            status = "partial"
        else:
            return self._abstain(task, "Task does not allow accessibility mapping output for available evidence.")

        confidence = _confidence(task, status=status)
        if confidence <= 0:
            return self._abstain(task, "Task confidence ceiling does not allow accessibility mapping output.")

        cited_ids = [str(item["evidence_id"]) for item in items]
        rule_ids = _rule_ids(items)
        if status == "fail":
            reasoning = (
                f"Local accessibility mapping found {counts['violation']} axe-core violation rule(s) "
                f"mapped to this GIGW clause. Rules: {', '.join(rule_ids)}. "
                "Fail is emitted only because this task explicitly permits final fail judgement."
            )
            action = "Correct the cited axe-core violations and rerun the rendered accessibility audit."
        else:
            reasoning = (
                f"Local accessibility mapping found axe-core evidence for this GIGW clause "
                f"with {counts['violation']} violation and {counts['incomplete']} incomplete rule(s). "
                f"Rules: {', '.join(rule_ids)}. This is a bounded mapping observation, not a full pass."
            )
            action = "Review the cited axe-core evidence and confirm any incomplete results manually."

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
