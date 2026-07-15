from __future__ import annotations

from app.ai.local_accessibility import LocalAccessibilityMappingAdapter
from app.ai.validator import validate_ai_candidate


def _task(*, status: str = "violation", allow_fail: bool = True) -> dict:
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses = []
    if allow_fail:
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
    return {
        "task_id": "accessibility:A07:fixture",
        "clause_id": "A07",
        "domain": "accessibility",
        "title": "Use of standard accessibility features",
        "reference": "GIGW 3.0 Accessibility Guideline 7",
        "severity": "major",
        "primary_method": "accessibility_engine",
        "ai_roles": ["accessibility_mapping"],
        "evidence_ids": ["ev:axe"],
        "evidence_items": [
            {
                "evidence_id": "ev:axe",
                "evidence_type": "external_accessibility_rule",
                "source_layer": "reviewed_regression_fixture",
                "page_url": "https://fixture.example/a07",
                "key": "aria-valid-attr",
                "summary": "Synthetic axe rule.",
                "value": {
                    "engine": "axe-core",
                    "rule_id": "aria-valid-attr",
                    "status": status,
                    "related_gigw_clauses": ["A07"],
                    "nodes": [{"target": ["#bad"], "failure_summary": "Synthetic failure"}],
                },
                "evidence_quality": "verified",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": allow_fail,
        "allowed_final_statuses": allowed_final_statuses,
        "allowed_output_statuses": allowed_output_statuses,
        "confidence_ceiling": 0.95,
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [],
    }


def test_local_accessibility_adapter_emits_fail_for_allowed_violation() -> None:
    task = _task(status="violation", allow_fail=True)
    candidate = LocalAccessibilityMappingAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "fail"
    assert candidate["evidence_ids"] == ["ev:axe"]
    assert "axe-core violation" in candidate["reasoning_summary"]
    assert validation.valid is True


def test_local_accessibility_adapter_downgrades_violation_to_partial_without_final_fail_permission() -> None:
    task = _task(status="violation", allow_fail=False)
    candidate = LocalAccessibilityMappingAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "partial"
    assert validation.valid is True


def test_local_accessibility_adapter_maps_incomplete_to_partial() -> None:
    task = _task(status="incomplete", allow_fail=True)
    candidate = LocalAccessibilityMappingAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "incomplete" in candidate["reasoning_summary"]


def test_local_accessibility_adapter_abstains_without_actionable_rule() -> None:
    task = _task(status="pass", allow_fail=True)
    candidate = LocalAccessibilityMappingAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "abstain"
    assert candidate["evidence_ids"] == []
    assert validation.valid is True
