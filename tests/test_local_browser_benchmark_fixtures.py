import json

from app.ai.benchmark import load_benchmark_cases
from app.ai.browser_benchmark_fixtures import (
    BROWSER_JUDGEMENT_CLAUSE_IDS,
    build_local_browser_benchmark_payload,
)
from scripts.run_local_browser_benchmarks import run


def test_local_browser_benchmark_covers_all_browser_automation_clauses() -> None:
    payload = build_local_browser_benchmark_payload()
    cases = payload["cases"]
    covered = {case["task"]["clause_id"] for case in cases}
    statuses = {case["expectation"]["expected_status"] for case in cases}

    assert len(BROWSER_JUDGEMENT_CLAUSE_IDS) == 27
    assert set(BROWSER_JUDGEMENT_CLAUSE_IDS).issubset(covered)
    assert statuses == {"abstain", "fail", "partial"}
    assert payload["case_count"] == len(BROWSER_JUDGEMENT_CLAUSE_IDS) + 2


def test_local_browser_benchmark_runner_writes_ready_layer_artifacts(tmp_path) -> None:
    summary = run(tmp_path)

    assert summary["case_count"] == len(BROWSER_JUDGEMENT_CLAUSE_IDS) + 2
    assert summary["browser_clause_count"] == len(BROWSER_JUDGEMENT_CLAUSE_IDS)
    assert summary["results"]["suite"]["adapter_gate_passed"] is True
    assert summary["results"]["suite"]["benchmark_pass_rate"] == 1.0
    assert summary["results"]["browser_ready_for_scoring"] is True
    assert summary["results"]["browser_readiness_violations"] == []

    cases = load_benchmark_cases(summary["benchmark_file"])
    readiness = json.loads(open(summary["reports"]["browser_readiness"], encoding="utf-8").read())
    assert len(cases) == summary["case_count"]
    assert readiness["layer_id"] == "browser_judgement"
    assert readiness["ready_for_scoring"] is True
