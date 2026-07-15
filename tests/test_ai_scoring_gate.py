from __future__ import annotations

from app.ai.scoring_gate import (
    gate_ai_findings_for_scoring,
    merge_ai_findings_for_engine,
    validate_ai_scoring_gate,
)


def _finding(clause_id: str = "Q09", roles: list[str] | None = None) -> dict:
    return {
        "clause_id": clause_id,
        "status": "partial",
        "metadata": {
            "ai_task_id": f"task-{clause_id}",
            "ai_roles": roles or ["rag_mapping", "nlp_judgement"],
        },
    }


def test_ai_scoring_gate_allows_finding_when_all_required_layers_are_ready() -> None:
    finding = _finding()

    result = gate_ai_findings_for_scoring(
        {"accepted_findings": [finding]},
        {
            "layers": {
                "rag_mapping": {"ready_for_scoring": True},
                "nlp_judgement": {"ready_for_scoring": True},
                "vlm_judgement": {"ready_for_scoring": False},
            }
        },
    )

    assert result["accepted_findings"] == [finding]
    assert result["blocked_findings"] == []
    assert result["summary"]["scoring_accepted_ai_finding_count"] == 1


def test_ai_scoring_gate_blocks_validated_finding_when_layer_is_not_ready() -> None:
    finding = _finding()

    result = gate_ai_findings_for_scoring(
        {"accepted_findings": [finding]},
        {
            "layers": {
                "rag_mapping": {"ready_for_scoring": True},
                "nlp_judgement": {"ready_for_scoring": False},
                "vlm_judgement": {"ready_for_scoring": False},
            }
        },
    )

    assert result["accepted_findings"] == []
    assert result["blocked_findings"][0]["clause_id"] == "Q09"
    assert result["blocked_findings"][0]["blocked_layers"] == ["nlp_judgement"]
    assert "nlp_judgement_not_ready_for_scoring" in result["blocked_findings"][0]["reasons"]
    assert result["summary"]["blocked_ai_finding_count"] == 1


def test_ai_scoring_gate_blocks_when_no_readiness_is_attached() -> None:
    result = gate_ai_findings_for_scoring(
        {
            "accepted_findings": [
                _finding("Q01", ["rag_mapping", "vlm_judgement"]),
                _finding("A10", ["rag_mapping", "browser_judgement"]),
            ]
        },
        None,
    )

    assert result["accepted_findings"] == []
    assert result["blocked_findings"][0]["blocked_layers"] == [
        "rag_mapping",
        "vlm_judgement",
    ]
    assert result["blocked_findings"][1]["blocked_layers"] == [
        "browser_judgement",
        "rag_mapping",
    ]


def test_ai_scoring_gate_requires_non_nlp_judgement_layers() -> None:
    browser_finding = _finding("A10", ["rag_mapping", "browser_judgement"])
    accessibility_finding = _finding("A14", ["rag_mapping", "accessibility_mapping"])
    document_finding = _finding("L03", ["rag_mapping", "document_judgement"])

    result = gate_ai_findings_for_scoring(
        {"accepted_findings": [browser_finding, accessibility_finding, document_finding]},
        {
            "layers": {
                "rag_mapping": {"ready_for_scoring": True},
                "browser_judgement": {"ready_for_scoring": True},
                "accessibility_mapping": {"ready_for_scoring": False},
                "document_judgement": {"ready_for_scoring": False},
            }
        },
    )

    assert result["accepted_findings"] == [browser_finding]
    assert [item["clause_id"] for item in result["blocked_findings"]] == ["A14", "L03"]
    assert result["blocked_findings"][0]["blocked_layers"] == ["accessibility_mapping"]
    assert result["blocked_findings"][1]["blocked_layers"] == ["document_judgement"]


def test_ai_scoring_gate_validator_accepts_consistent_gate_output() -> None:
    ai_execution = {"accepted_findings": [_finding()]}
    readiness = {
        "layers": {
            "rag_mapping": {"ready_for_scoring": True},
            "nlp_judgement": {"ready_for_scoring": True},
        }
    }
    gate = gate_ai_findings_for_scoring(ai_execution, readiness)

    result = validate_ai_scoring_gate(ai_execution, readiness, gate)

    assert result.valid is True
    assert result.errors == []


def test_ai_scoring_gate_validator_rejects_tampered_gate_output() -> None:
    ai_execution = {"accepted_findings": [_finding()]}
    readiness = {
        "layers": {
            "rag_mapping": {"ready_for_scoring": False},
            "nlp_judgement": {"ready_for_scoring": False},
        }
    }
    gate = {
        **gate_ai_findings_for_scoring(ai_execution, readiness),
        "accepted_findings": [_finding()],
        "blocked_findings": [],
        "scoring_accepted_ai_finding_count": 1,
        "blocked_ai_finding_count": 0,
        "summary": {
            "input_accepted_ai_finding_count": 1,
            "scoring_accepted_ai_finding_count": 1,
            "blocked_ai_finding_count": 0,
        },
    }

    result = validate_ai_scoring_gate(ai_execution, readiness, gate)

    assert result.valid is False
    assert "ai_scoring_gate.accepted_findings does not match readiness gate output." in result.errors
    assert "ai_scoring_gate.blocked_findings does not match readiness gate output." in result.errors


def test_ai_merge_adds_only_scoring_ready_findings_to_engine_candidates() -> None:
    seed = [{"clause_id": "Q05", "status": "pass", "metadata": {}}]
    ai_finding = _finding("Q09")

    merged, trace = merge_ai_findings_for_engine(
        seed,
        {
            "accepted_findings": [ai_finding],
            "blocked_ai_finding_count": 2,
        },
        {"valid": True},
    )

    assert merged == [*seed, ai_finding]
    assert trace["merge_status"] == "completed"
    assert trace["input_finding_count"] == 1
    assert trace["merged_ai_finding_count"] == 1
    assert trace["blocked_ai_finding_count"] == 2
    assert trace["output_finding_count"] == 2
    assert trace["merged_clause_ids"] == ["Q09"]


def test_ai_merge_blocks_all_ai_findings_when_gate_validation_fails() -> None:
    seed = [{"clause_id": "Q05", "status": "pass", "metadata": {}}]

    merged, trace = merge_ai_findings_for_engine(
        seed,
        {"accepted_findings": [_finding("Q09")]},
        {"valid": False, "errors": ["tampered_gate"]},
    )

    assert merged == seed
    assert trace["merge_status"] == "blocked_invalid_ai_scoring_gate"
    assert trace["merged_ai_finding_count"] == 0
    assert trace["errors"] == ["tampered_gate"]


def test_ai_merge_deduplicates_existing_ai_findings() -> None:
    ai_finding = _finding("Q09")

    merged, trace = merge_ai_findings_for_engine(
        [ai_finding],
        {"accepted_findings": [ai_finding]},
        {"valid": True},
    )

    assert merged == [ai_finding]
    assert trace["merged_ai_finding_count"] == 0
    assert trace["duplicate_ai_finding_count"] == 1
