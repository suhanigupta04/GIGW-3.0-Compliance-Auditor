from __future__ import annotations

from dataclasses import dataclass
from typing import Any


MAX_CONFIDENCE = 0.72
PARTIAL_CONFIDENCE = 0.58


def _visual_inputs(task: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item
        for item in task.get("visual_inputs") or []
        if isinstance(item, dict) and item.get("input_id")
    ]


def _evidence_ids(task: dict[str, Any]) -> list[str]:
    return [str(evidence_id) for evidence_id in task.get("evidence_ids") or []]


def _visual_input_ids(task: dict[str, Any]) -> list[str]:
    return [str(item["input_id"]) for item in _visual_inputs(task)]


def _task_text(task: dict[str, Any]) -> str:
    fragments: list[str] = [
        str(task.get("clause_id") or ""),
        str(task.get("title") or ""),
        str(task.get("official_statement") or ""),
        str(task.get("evaluator_action") or ""),
    ]
    for visual_input in _visual_inputs(task):
        fragments.extend(
            str(visual_input.get(key) or "")
            for key in ("input_id", "screenshot_path", "page_url", "viewport_name", "status")
        )
    for item in task.get("evidence_items") or []:
        if isinstance(item, dict):
            fragments.extend(
                str(item.get(key) or "")
                for key in ("summary", "value", "key", "evidence_type", "source_layer")
            )
    return " ".join(fragments).lower()


def _confidence(task: dict[str, Any], *, status: str) -> float:
    ceiling = float(task.get("confidence_ceiling") or 0.0)
    if ceiling <= 0:
        return 0.0
    base = MAX_CONFIDENCE if status == "fail" else PARTIAL_CONFIDENCE
    return round(min(ceiling, base), 4)


def _is_visual_task(task: dict[str, Any]) -> bool:
    roles = {str(role) for role in task.get("ai_roles") or []}
    return task.get("primary_method") == "vlm" or "vlm_judgement" in roles


@dataclass(frozen=True)
class LocalVisualEvidenceAdapter:
    """Deterministic visual-evidence mapper for VLM-designated GIGW tasks.

    This adapter is not a replacement for an external vision-language model.
    It converts already-collected screenshot/visual-input evidence into a
    validated AI-layer candidate so the engine can account for visual evidence
    consistently. It only emits final failures for task-authorized direct visual
    issue signals; otherwise it emits bounded visual observations.
    """

    adapter_id: str = "local_visual/screenshot_evidence_mapping"
    model_name: str = "local_visual_screenshot_evidence_mapping_v1"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        if not _is_visual_task(task):
            return self._abstain(task, "Task is not a VLM/visual judgement task.")

        visual_inputs = _visual_inputs(task)
        evidence_ids = _evidence_ids(task)
        if not visual_inputs or not evidence_ids:
            return self._abstain(
                task,
                "No screenshot visual input and matching evidence id were available.",
            )

        allowed_statuses = set(task.get("allowed_output_statuses") or [])
        allowed_final_statuses = set(task.get("allowed_final_statuses") or [])
        text = _task_text(task)
        direct_visual_failure = any(
            marker in text
            for marker in (
                "colour_only_fail",
                "color_only_fail",
                "depends on a red colour cue",
                "colour cue",
                "color cue",
                "only by colour",
                "only by color",
            )
        )
        explicit_insufficient_visual_context = any(
            marker in text
            for marker in (
                "no_identity",
                "generic_no_identity",
                "no visual identity",
                "no identity context",
                "does not provide enough visual evidence",
            )
        )

        if explicit_insufficient_visual_context:
            return self._abstain(
                task,
                "Screenshot evidence is present, but it explicitly lacks enough visual identity context for this visual clause.",
            )

        if (
            direct_visual_failure
            and "fail" in allowed_statuses
            and "fail" in allowed_final_statuses
            and task.get("final_judgement_allowed") is True
        ):
            status = "fail"
            reasoning = (
                "Screenshot evidence contains a direct visual failure signal for this "
                "clause and the task explicitly allows final visual fail judgement."
            )
            action = "Correct the cited visual cue issue and rerun rendered visual evidence capture."
        elif "partial" in allowed_statuses:
            status = "partial"
            reasoning = (
                "Screenshot evidence is available and cited for this visual GIGW clause. "
                "The local visual mapper records the bounded observation without claiming "
                "an external VLM semantic judgement."
            )
            action = (
                "Use the cited screenshot input for final visual review or configure an "
                "external VLM adapter for semantic visual judgement."
            )
        else:
            return self._abstain(task, "Task does not allow visual output for available evidence.")

        confidence = _confidence(task, status=status)
        if confidence <= 0:
            return self._abstain(task, "Task confidence ceiling does not allow visual output.")

        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": status,
            "confidence": confidence,
            "reference": task.get("reference"),
            "evidence_ids": evidence_ids[:5],
            "visual_input_ids": _visual_input_ids(task)[:5],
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
            "visual_input_ids": [],
            "reasoning_summary": reason,
            "model_name": self.model_name,
            "adapter_id": self.adapter_id,
        }
