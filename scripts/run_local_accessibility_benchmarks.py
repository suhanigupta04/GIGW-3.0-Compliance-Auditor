from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.accessibility_benchmark_fixtures import (
    ACCESSIBILITY_MAPPING_CLAUSE_IDS,
    BENCHMARK_ID,
    build_local_accessibility_benchmark_payload,
)
from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_coverage import BenchmarkCoverageConfig
from app.ai.benchmark_gate import BenchmarkGateConfig
from app.ai.benchmark_quality import BenchmarkQualityConfig
from app.ai.benchmark_readiness import (
    build_default_ai_layer_readiness_policies,
    evaluate_ai_layer_readiness,
)
from app.ai.benchmark_suite import run_benchmark_suite
from app.ai.local_accessibility import LocalAccessibilityMappingAdapter
from app.core.config import DEFAULT_DATA_DIR


DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "benchmarks"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _suite_config() -> tuple[BenchmarkCoverageConfig, BenchmarkQualityConfig, BenchmarkGateConfig]:
    coverage = BenchmarkCoverageConfig(
        min_total_cases=len(ACCESSIBILITY_MAPPING_CLAUSE_IDS),
        required_clause_ids=set(ACCESSIBILITY_MAPPING_CLAUSE_IDS),
        required_methods={"accessibility_engine"},
        required_ai_roles={"accessibility_mapping"},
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
    payload = build_local_accessibility_benchmark_payload()
    benchmark_path = output_dir / f"{BENCHMARK_ID}.json"
    _write_json(benchmark_path, payload)
    cases = load_benchmark_cases(
        benchmark_path,
        require_reviewed=True,
        require_candidate=False,
    )
    coverage, quality, gate = _suite_config()
    report = run_benchmark_suite(
        cases,
        LocalAccessibilityMappingAdapter(),
        coverage_config=coverage,
        quality_config=quality,
        gate_config=gate,
    )
    suite_path = output_dir / "local_accessibility_benchmark_report.json"
    adapter_path = output_dir / "local_accessibility_adapter_report.json"
    _write_json(suite_path, report)
    _write_json(adapter_path, report["adapter_benchmark"])

    readiness = evaluate_ai_layer_readiness(
        cases,
        report["adapter_benchmark"],
        build_default_ai_layer_readiness_policies()["accessibility_mapping"],
    )
    readiness_path = output_dir / "local_accessibility_layer_readiness.json"
    _write_json(readiness_path, readiness)

    summary = {
        "schema_version": "1.0",
        "benchmark_file": str(benchmark_path),
        "case_count": len(cases),
        "reports": {
            "suite": str(suite_path),
            "adapter": str(adapter_path),
            "accessibility_readiness": str(readiness_path),
        },
        "results": {
            "suite": report["summary"],
            "accessibility_ready_for_scoring": readiness["ready_for_scoring"],
            "accessibility_readiness_violations": readiness["violations"],
        },
        "production_note": (
            "This benchmarks deterministic axe/WCAG-to-GIGW accessibility mapping. "
            "It does not claim whole-site accessibility compliance."
        ),
    }
    summary_path = output_dir / "local_accessibility_benchmark_summary.json"
    _write_json(summary_path, summary)
    return summary


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate and run reviewed local accessibility-mapping benchmarks.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where benchmark corpus and reports will be written.",
    )
    args = parser.parse_args(argv)
    summary = run(Path(args.output_dir))
    print(json.dumps(summary, indent=2))
    return 0 if summary["results"]["suite"]["adapter_gate_passed"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
