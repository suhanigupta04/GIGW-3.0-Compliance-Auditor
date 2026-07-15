from __future__ import annotations

from app.ai.adapters import StaticCandidateAIAdapter
from app.ai.benchmark_coverage import BenchmarkCoverageConfig
from app.ai.benchmark_gate import BenchmarkGateConfig
from app.ai.benchmark_quality import BenchmarkQualityConfig
from app.ai.benchmark_suite import run_benchmark_suite
from app.ai.local_nlp import LocalNLPBoundedAdapter
from app.ai.local_rag import LocalRAGBoundedAdapter
from app.knowledge.clauses_loader import get_clause_catalog


def _task() -> dict:
    return {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "Homepage title",
        "official_statement": "Official statement fixture.",
        "evaluator_action": "Evaluator action fixture.",
        "severity": "medium",
        "primary_method": "nlp",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "guideline_version": "GIGW 3.0",
        "catalog_record_hash": "hash-q09",
        "official_clause_context": {},
        "automation_context": {},
        "allowed_output_statuses": ["partial", "abstain"],
        "allowed_final_statuses": [],
        "final_judgement_allowed": False,
        "execution_allowed": True,
        "confidence_ceiling": 0.55,
        "evidence_ids": ["ev:title"],
        "evidence_items": [],
        "visual_inputs": [],
        "ai_roles": ["nlp"],
        "limitations": [],
    }


def _candidate(**overrides: object) -> dict:
    candidate = {
        "task_id": "ai:Q09:homepage",
        "clause_id": "Q09",
        "status": "partial",
        "confidence": 0.5,
        "reference": "GIGW 3.0 Quality Guideline 9",
        "evidence_ids": ["ev:title"],
        "reasoning_summary": "The title evidence is present.",
    }
    candidate.update(overrides)
    return candidate


def _case(**overrides: object) -> dict:
    case = {
        "case_id": "case-q09",
        "review_status": "reviewed",
        "task": _task(),
        "candidate": _candidate(),
        "expectation": {
            "expected_valid": True,
            "expected_status": "partial",
            "required_evidence_ids": ["ev:title"],
            "max_confidence": 0.55,
        },
    }
    case.update(overrides)
    return case


def test_run_benchmark_suite_passes_when_all_layers_pass() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={"ai:Q09:homepage": _candidate()}
    )

    suite = run_benchmark_suite(
        [_case()],
        adapter,
        coverage_config=BenchmarkCoverageConfig(required_clause_ids={"Q09"}),
        gate_config=BenchmarkGateConfig(min_pass_rate=1.0),
    )

    assert suite["passed"] is True
    assert suite["provenance"]["case_count"] == 1
    assert suite["provenance"]["benchmark_cases_hash"]
    assert suite["summary"] == {
        "contract_valid": True,
        "coverage_passed": True,
        "quality_passed": True,
        "adapter_gate_passed": True,
        "benchmark_pass_rate": 1.0,
        "adapter_error_count": 0,
        "total_cases": 1,
        "failed_case_ids": [],
    }


def test_run_benchmark_suite_fails_on_contract_error() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={"ai:Q09:homepage": _candidate()}
    )

    suite = run_benchmark_suite(
        [
            _case(
                expectation={
                    "expected_valid": True,
                    "expected_status": "pass",
                }
            )
        ],
        adapter,
    )

    assert suite["passed"] is False
    assert suite["summary"]["contract_valid"] is False


def test_run_benchmark_suite_fails_on_coverage_error() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={"ai:Q09:homepage": _candidate()}
    )

    suite = run_benchmark_suite(
        [_case()],
        adapter,
        coverage_config=BenchmarkCoverageConfig(required_clause_ids={"A01"}),
    )

    assert suite["passed"] is False
    assert suite["summary"]["coverage_passed"] is False


def test_run_benchmark_suite_fails_on_strict_quality_error() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={"ai:Q09:homepage": _candidate()}
    )

    suite = run_benchmark_suite(
        [_case()],
        adapter,
        quality_config=BenchmarkQualityConfig(
            require_case_source=True,
            require_task_hash=True,
            require_expected_reviewer=True,
            min_reviewed_case_ratio=1.0,
        ),
    )

    assert suite["passed"] is False
    assert suite["summary"]["quality_passed"] is False
    assert suite["quality"]["violations"]


def test_run_benchmark_suite_fails_on_adapter_gate_error() -> None:
    adapter = StaticCandidateAIAdapter(
        candidates_by_task_id={
            "ai:Q09:homepage": _candidate(status="abstain", confidence=0.0, evidence_ids=[])
        }
    )

    suite = run_benchmark_suite([_case()], adapter)

    assert suite["passed"] is False
    assert suite["summary"]["adapter_gate_passed"] is False
    assert suite["adapter_benchmark"]["summary"]["failed_case_ids"] == ["case-q09"]


def test_run_benchmark_suite_can_approve_local_nlp_profile_adapter() -> None:
    case = _case(
        candidate=None,
        task={
            **_task(),
            "evidence_items": [
                {
                    "evidence_id": "ev:title",
                    "evidence_type": "rendered_text",
                    "source_layer": "rendered_page",
                    "page_url": "https://example.gov.in/about",
                    "key": "visible_text_sample",
                    "summary": "About Us page text.",
                    "value": "About Us page describes department mission, citizen services, schemes, functions, and objectives.",
                    "evidence_quality": "verified",
                }
            ],
        },
    )
    case.pop("candidate")

    suite = run_benchmark_suite(
        [case],
        LocalNLPBoundedAdapter(),
        coverage_config=BenchmarkCoverageConfig(
            required_clause_ids={"Q09"},
            required_expected_statuses={"partial"},
        ),
        gate_config=BenchmarkGateConfig(min_pass_rate=1.0),
    )

    assert suite["passed"] is True
    assert suite["adapter_benchmark"]["adapter_id"] == "local_nlp/bounded_text_signal"
    assert suite["adapter_benchmark"]["results"][0]["candidate"]["status"] == "partial"


def test_run_benchmark_suite_can_approve_local_rag_profile_adapter() -> None:
    clause = get_clause_catalog().require("Q09")
    case = _case(
        candidate=None,
        task={
            **_task(),
            "clause_id": clause.clause_id,
            "domain": clause.domain.value,
            "title": clause.title,
            "official_statement": clause.statement,
            "evaluator_action": clause.evaluator_action,
            "reference": clause.gigw_reference,
            "guideline_version": clause.guideline_version,
            "catalog_record_hash": clause.catalog_record_hash,
            "evidence_items": [
                {
                    "evidence_id": "ev:title",
                    "evidence_type": "rendered_text",
                    "source_layer": "rendered_page",
                    "page_url": "https://example.gov.in/about",
                    "key": "visible_text_sample",
                    "summary": "About Us page text.",
                    "value": "About Us page describes department mission, citizen services, schemes, functions, and objectives.",
                    "evidence_quality": "verified",
                }
            ],
        },
    )
    case.pop("candidate")

    suite = run_benchmark_suite(
        [case],
        LocalRAGBoundedAdapter(),
        coverage_config=BenchmarkCoverageConfig(
            required_clause_ids={"Q09"},
            required_expected_statuses={"partial"},
        ),
        gate_config=BenchmarkGateConfig(min_pass_rate=1.0),
    )

    assert suite["passed"] is True
    assert suite["adapter_benchmark"]["adapter_id"] == "local_rag/catalog_grounded_text_signal"
    assert suite["adapter_benchmark"]["results"][0]["candidate"]["status"] == "partial"
