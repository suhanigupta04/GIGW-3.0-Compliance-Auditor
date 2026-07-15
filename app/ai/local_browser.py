from __future__ import annotations

from dataclasses import dataclass
from typing import Any


MAX_CONFIDENCE = 0.88
PARTIAL_CONFIDENCE = 0.62
FAIL_STATUSES = {"fail", "failed", "violation", "error", "broken", "missing"}
PARTIAL_STATUSES = {"partial", "warning", "incomplete", "needs_review", "observed"}


def _actionable_browser_items(task: dict[str, Any]) -> list[dict[str, Any]]:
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
        items.append({**item, "_browser_status": status, "_browser_value": value})
    return items


def _confidence(task: dict[str, Any], *, status: str) -> float:
    ceiling = float(task.get("confidence_ceiling") or 0.0)
    if ceiling <= 0:
        return 0.0
    base = MAX_CONFIDENCE if status == "fail" else PARTIAL_CONFIDENCE
    return round(min(ceiling, base), 4)


def _status_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "fail": sum(1 for item in items if item.get("_browser_status") in FAIL_STATUSES),
        "partial": sum(1 for item in items if item.get("_browser_status") in PARTIAL_STATUSES),
    }


def _signal_names(items: list[dict[str, Any]]) -> list[str]:
    names: list[str] = []
    for item in items:
        value = item.get("_browser_value") or {}
        name = value.get("check_id") or value.get("signal") or item.get("key")
        if name:
            names.append(str(name))
    return sorted(dict.fromkeys(names))


@dataclass(frozen=True)
class LocalBrowserJudgementAdapter:
    """Deterministic rendered-browser evidence mapper for GIGW browser clauses."""

    adapter_id: str = "local_browser/rendered_evidence_mapping"
    model_name: str = "local_browser_rendered_evidence_mapping_v1"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        roles = set(task.get("ai_roles") or [])
        if task.get("primary_method") != "browser_automation" and "browser_judgement" not in roles:
            return self._abstain(task, "Task is not a browser-automation judgement task.")

        items = _actionable_browser_items(task)
        if not items:
            return self._abstain(task, "No actionable rendered-browser evidence was present.")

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
            return self._abstain(task, "Task does not allow browser judgement output for available evidence.")

        confidence = _confidence(task, status=status)
        if confidence <= 0:
            return self._abstain(task, "Task confidence ceiling does not allow browser judgement output.")

        cited_ids = [str(item["evidence_id"]) for item in items]
        signals = _signal_names(items)
        signal_text = ", ".join(signals) if signals else "unspecified rendered-browser signal"
        if status == "fail":
            reasoning = (
                f"Rendered-browser evidence contains {counts['fail']} failing signal(s) "
                f"mapped to this GIGW clause: {signal_text}. Final fail is emitted only "
                "because the task explicitly permits final browser judgement."
            )
            action = "Fix the cited rendered-page interaction or viewport issue and rerun the browser audit."
        else:
            reasoning = (
                f"Rendered-browser evidence contains {counts['fail']} failing and "
                f"{counts['partial']} partial signal(s) for this GIGW clause: {signal_text}. "
                "This is a bounded browser observation, not a full compliance conclusion."
            )
            action = "Review the cited rendered-browser evidence before using it in final scoring."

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
