from app.ai.local_document import LocalDocumentJudgementAdapter


def _task(status: str | None = "invalid", *, case_kind: str = "fail") -> dict:
    evidence_id = f"ev:document:l03:{case_kind}"
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses = []
    final_allowed = False
    if case_kind == "fail":
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
        final_allowed = True
    value = (
        {"status": status, "document_id": "wim-order", "proof_type": "designation-order"}
        if status
        else {"status": "unavailable"}
    )
    return {
        "task_id": f"task:{case_kind}",
        "clause_id": "L03",
        "reference": "GIGW 3.0 Lifecycle Guideline 3",
        "primary_method": "backend_audit",
        "ai_roles": ["document_judgement"],
        "evidence_ids": [evidence_id],
        "evidence_items": [
            {
                "evidence_id": evidence_id,
                "evidence_type": "backend_document_evidence",
                "key": "designation-order",
                "value": value,
            }
        ],
        "execution_allowed": True,
        "final_judgement_allowed": final_allowed,
        "allowed_output_statuses": allowed_output_statuses,
        "allowed_final_statuses": allowed_final_statuses,
        "confidence_ceiling": 0.86,
    }


def test_local_document_adapter_emits_fail_only_when_final_judgement_is_allowed() -> None:
    candidate = LocalDocumentJudgementAdapter().generate(_task("invalid", case_kind="fail"))

    assert candidate["status"] == "fail"
    assert candidate["confidence"] == 0.86
    assert candidate["evidence_ids"] == ["ev:document:l03:fail"]
    assert candidate["adapter_id"] == "local_document/backend_document_mapping"


def test_local_document_adapter_emits_partial_for_verified_document_evidence() -> None:
    candidate = LocalDocumentJudgementAdapter().generate(_task("verified", case_kind="partial"))

    assert candidate["status"] == "partial"
    assert candidate["confidence"] == 0.64
    assert candidate["evidence_ids"] == ["ev:document:l03:partial"]


def test_local_document_adapter_abstains_without_actionable_document_evidence() -> None:
    candidate = LocalDocumentJudgementAdapter().generate(_task(None, case_kind="abstain"))

    assert candidate["status"] == "abstain"
    assert candidate["confidence"] == 0.0
    assert candidate["evidence_ids"] == []
