from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_coverage import BenchmarkCoverageConfig
from app.ai.benchmark_gate import BenchmarkGateConfig
from app.ai.benchmark_quality import BenchmarkQualityConfig
from app.ai.benchmark_readiness import evaluate_default_ai_layer_readiness
from app.ai.benchmark_suite import run_benchmark_suite
from app.ai.local_benchmark_fixtures import build_local_nlp_benchmark_payload
from app.ai.local_nlp import CLAUSE_PROFILES, LocalNLPBoundedAdapter
from app.ai.local_rag import LocalRAGBoundedAdapter
from app.core.config import DEFAULT_DATA_DIR


DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "benchmarks"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _suite_config() -> tuple[BenchmarkCoverageConfig, BenchmarkQualityConfig, BenchmarkGateConfig]:
    required_clause_ids = set(CLAUSE_PROFILES)
    coverage = BenchmarkCoverageConfig(
        min_total_cases=len(required_clause_ids),
        required_clause_ids=required_clause_ids,
        required_methods={"nlp"},
        required_ai_roles={"rag_mapping", "nlp_judgement"},
        required_expected_statuses={"abstain", "fail", "partial"},
        min_cases_per_clause=1,
        require_all_reviewed=True,
    )
    quality = BenchmarkQualityConfig(
        require_case_source=True,
        require_task_hash=True,
        require_expected_reviewer=True,
        allowed_source_types={"reviewed_regression_fixture"},
        min_reviewed_case_ratio=1.0,
    )
    gate = BenchmarkGateConfig(
        min_pass_rate=1.0,
        max_failed_cases=0,
        max_adapter_errors=0,
        max_validation_errors=0,
        max_evidence_citation_errors=0,
        max_status_errors=0,
        min_per_clause_pass_rate=1.0,
    )
    return coverage, quality, gate


def run(output_dir: Path = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    payload = build_local_nlp_benchmark_payload()
    benchmark_path = output_dir / "local_nlp_rag_reviewed_regression_v1.json"
    _write_json(benchmark_path, payload)
    cases = load_benchmark_cases(
        benchmark_path,
        require_reviewed=True,
        require_candidate=False,
    )
    coverage, quality, gate = _suite_config()

    local_nlp_report = run_benchmark_suite(
        cases,
        LocalNLPBoundedAdapter(),
        coverage_config=coverage,
        quality_config=quality,
        gate_config=gate,
    )
    local_rag_report = run_benchmark_suite(
        cases,
        LocalRAGBoundedAdapter(),
        coverage_config=coverage,
        quality_config=quality,
        gate_config=gate,
    )
    local_nlp_path = output_dir / "local_nlp_benchmark_report.json"
    local_rag_path = output_dir / "local_rag_benchmark_report.json"
    local_nlp_adapter_path = output_dir / "local_nlp_adapter_report.json"
    local_rag_adapter_path = output_dir / "local_rag_adapter_report.json"
    _write_json(local_nlp_path, local_nlp_report)
    _write_json(local_rag_path, local_rag_report)
    _write_json(local_nlp_adapter_path, local_nlp_report["adapter_benchmark"])
    _write_json(local_rag_adapter_path, local_rag_report["adapter_benchmark"])

    readiness = evaluate_default_ai_layer_readiness(
        cases,
        {
            "rag_mapping": local_rag_report["adapter_benchmark"],
            "nlp_judgement": local_nlp_report["adapter_benchmark"],
        },
    )
    readiness_path = output_dir / "local_ai_layer_readiness.json"
    _write_json(readiness_path, readiness)

    summary = {
        "schema_version": "1.0",
        "benchmark_file": str(benchmark_path),
        "case_count": len(cases),
        "reports": {
            "local_nlp": str(local_nlp_path),
            "local_rag": str(local_rag_path),
            "local_nlp_adapter": str(local_nlp_adapter_path),
            "local_rag_adapter": str(local_rag_adapter_path),
            "default_layer_readiness": str(readiness_path),
        },
        "results": {
            "local_nlp": local_nlp_report["summary"],
            "local_rag": local_rag_report["summary"],
            "default_layer_readiness": readiness["summary"],
        },
        "production_note": (
            "These are local deterministic RAG/NLP regression benchmarks. "
            "External LLM/VLM models still require model-specific benchmark runs "
            "against reviewed visual/text cases before deployment for scoring."
        ),
    }
    summary_path = output_dir / "local_ai_benchmark_summary.json"
    _write_json(summary_path, summary)
    return summary


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate and run reviewed local AI benchmark fixtures.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where benchmark corpus and reports will be written.",
    )
    args = parser.parse_args(argv)
    summary = run(Path(args.output_dir))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
