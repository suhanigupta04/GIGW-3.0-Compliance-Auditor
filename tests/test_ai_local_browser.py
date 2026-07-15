from app.ai.local_browser import LocalBrowserJudgementAdapter


def _task(status: str | None = "violation", *, case_kind: str = "fail") -> dict:
    evidence_id = f"ev:browser:a10:{case_kind}"
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses = []
    final_allowed = False
    if case_kind == "fail":
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
        final_allowed = True
    value = {"status": status, "check_id": "keyboard-focus-check"} if status else {"status": "pass"}
    return {
        "task_id": f"task:{case_kind}",
        "clause_id": "A10",
        "reference": "GIGW 3.0 Accessibility Guideline 10",
        "primary_method": "browser_automation",
        "ai_roles": ["browser_judgement"],
        "evidence_ids": [evidence_id],
        "evidence_items": [
            {
                "evidence_id": evidence_id,
                "evidence_type": "rendered_browser_signal",
                "key": "keyboard-focus-check",
                "value": value,
            }
        ],
        "execution_allowed": True,
        "final_judgement_allowed": final_allowed,
        "allowed_output_statuses": allowed_output_statuses,
        "allowed_final_statuses": allowed_final_statuses,
        "confidence_ceiling": 0.88,
    }


def test_local_browser_adapter_emits_fail_only_when_final_judgement_is_allowed() -> None:
    candidate = LocalBrowserJudgementAdapter().generate(_task("violation", case_kind="fail"))

    assert candidate["status"] == "fail"
    assert candidate["confidence"] == 0.88
    assert candidate["evidence_ids"] == ["ev:browser:a10:fail"]
    assert candidate["adapter_id"] == "local_browser/rendered_evidence_mapping"


def test_local_browser_adapter_emits_partial_for_warning_signal() -> None:
    candidate = LocalBrowserJudgementAdapter().generate(_task("warning", case_kind="partial"))

    assert candidate["status"] == "partial"
    assert candidate["confidence"] == 0.62
    assert candidate["evidence_ids"] == ["ev:browser:a10:partial"]


def test_local_browser_adapter_abstains_without_actionable_rendered_evidence() -> None:
    candidate = LocalBrowserJudgementAdapter().generate(_task(None, case_kind="abstain"))

    assert candidate["status"] == "abstain"
    assert candidate["confidence"] == 0.0
    assert candidate["evidence_ids"] == []
