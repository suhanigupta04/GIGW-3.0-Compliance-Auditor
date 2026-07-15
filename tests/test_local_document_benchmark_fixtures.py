import json

from app.ai.benchmark import load_benchmark_cases
from app.ai.document_benchmark_fixtures import (
    DOCUMENT_JUDGEMENT_CLAUSE_IDS,
    build_local_document_benchmark_payload,
)
from scripts.run_local_document_benchmarks import run


def test_local_document_benchmark_covers_all_backend_audit_clauses() -> None:
    payload = build_local_document_benchmark_payload()
    cases = payload["cases"]
    covered = {case["task"]["clause_id"] for case in cases}
    statuses = {case["expectation"]["expected_status"] for case in cases}

    assert len(DOCUMENT_JUDGEMENT_CLAUSE_IDS) == 9
    assert set(DOCUMENT_JUDGEMENT_CLAUSE_IDS).issubset(covered)
    assert statuses == {"abstain", "fail", "partial"}
    assert payload["case_count"] == len(DOCUMENT_JUDGEMENT_CLAUSE_IDS) + 2


def test_local_document_benchmark_runner_writes_ready_layer_artifacts(tmp_path) -> None:
    summary = run(tmp_path)

    assert summary["case_count"] == len(DOCUMENT_JUDGEMENT_CLAUSE_IDS) + 2
    assert summary["document_clause_count"] == len(DOCUMENT_JUDGEMENT_CLAUSE_IDS)
    assert summary["results"]["suite"]["adapter_gate_passed"] is True
    assert summary["results"]["suite"]["benchmark_pass_rate"] == 1.0
    assert summary["results"]["document_ready_for_scoring"] is True
    assert summary["results"]["document_readiness_violations"] == []

    cases = load_benchmark_cases(summary["benchmark_file"])
    readiness = json.loads(open(summary["reports"]["document_readiness"], encoding="utf-8").read())
    assert len(cases) == summary["case_count"]
    assert readiness["layer_id"] == "document_judgement"
    assert readiness["ready_for_scoring"] is True
