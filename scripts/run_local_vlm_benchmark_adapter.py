from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.adapters import AIAdapter, AbstainingAIAdapter
from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_coverage import BenchmarkCoverageConfig
from app.ai.benchmark_gate import BenchmarkGateConfig
from app.ai.benchmark_quality import BenchmarkQualityConfig
from app.ai.benchmark_readiness import (
    build_default_ai_layer_readiness_policies,
    evaluate_ai_layer_readiness,
)
from app.ai.benchmark_suite import run_benchmark_suite
from app.ai.factory import build_ai_adapter_from_settings
from app.ai.model_preflight import preflight_ai_model
from app.ai.visual_benchmark_fixtures import BENCHMARK_ID
from app.ai.visual_payload import package_visual_input
from app.core.config import DEFAULT_DATA_DIR, AppSettings


DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "benchmarks"
DEFAULT_BENCHMARK_FILE = DEFAULT_OUTPUT_DIR / f"{BENCHMARK_ID}.json"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _visual_packaging_report(
    cases: list[dict[str, Any]],
    *,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    failures: list[str] = []
    for case in cases:
        case_id = str(case.get("case_id") or "")
        task = case.get("task") if isinstance(case.get("task"), dict) else {}
        for visual_input in task.get("visual_inputs") or []:
            if not isinstance(visual_input, dict):
                continue
            packaged = package_visual_input(
                visual_input,
                include_data=True,
                settings=settings,
            )
            transfer = packaged.get("image_transfer") or {}
            record = {
                "case_id": case_id,
                "input_id": packaged.get("input_id"),
                "screenshot_path": packaged.get("screenshot_path"),
                "embedded": bool(transfer.get("embedded")),
                "reason": transfer.get("reason"),
                "mime_type": transfer.get("mime_type"),
                "byte_count": transfer.get("byte_count"),
                "sha256": transfer.get("sha256"),
            }
            records.append(record)
            if not record["embedded"]:
                failures.append(
                    f"{case_id}:{record['input_id']}:{record['reason'] or 'not_embedded'}"
                )

    return {
        "schema_version": "1.0",
        "passed": not failures,
        "visual_input_count": len(records),
        "embedded_input_count": sum(1 for record in records if record["embedded"]),
        "failures": failures,
        "records": records,
        "note": (
            "This preflight checks whether benchmark screenshots can be safely embedded "
            "for a VLM adapter. It does not run the model."
        ),
    }


def _suite_config(cases: list[dict[str, Any]]) -> tuple[
    BenchmarkCoverageConfig,
    BenchmarkQualityConfig,
    BenchmarkGateConfig,
]:
    clause_ids = {
        str(case.get("task", {}).get("clause_id"))
        for case in cases
        if isinstance(case.get("task"), dict) and case.get("task", {}).get("clause_id")
    }
    expected_statuses = {
        str(case.get("expectation", {}).get("expected_status"))
        for case in cases
        if isinstance(case.get("expectation"), dict)
        and case.get("expectation", {}).get("expected_status")
    }
    coverage = BenchmarkCoverageConfig(
        min_total_cases=len(cases),
        required_clause_ids=clause_ids,
        required_methods={"vlm"},
        required_ai_roles={"vlm_judgement"},
        required_expected_statuses=expected_statuses,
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


def run(
    benchmark_file: Path = DEFAULT_BENCHMARK_FILE,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    adapter: AIAdapter | None = None,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    cases = load_benchmark_cases(
        benchmark_file,
        require_reviewed=True,
        require_candidate=False,
    )
    visual_packaging = _visual_packaging_report(cases, settings=settings)
    visual_packaging_path = output_dir / "local_vlm_visual_packaging_report.json"
    _write_json(visual_packaging_path, visual_packaging)

    if adapter is None:
        preflight = preflight_ai_model(settings).to_dict()
    else:
        preflight = {
            "schema_version": "1.0",
            "adapter": getattr(adapter, "adapter_id", "provided_adapter"),
            "ready_to_benchmark": True,
            "checks": {"kind": "provided_test_adapter"},
            "errors": [],
            "warnings": [
                "A test/provided adapter was injected; runtime endpoint preflight was not performed."
            ],
            "note": (
                "Preflight checks runtime adapter availability only. It does not prove "
                "benchmark accuracy or allow scoring by itself."
            ),
        }
    preflight_path = output_dir / "local_vlm_model_preflight_report.json"
    _write_json(preflight_path, preflight)

    preflight_blocked_execution = bool(adapter is None and not preflight["ready_to_benchmark"])
    selected_adapter = (
        AbstainingAIAdapter(
            adapter_id="abstain/vlm_model_preflight_failed",
            model_name=str(preflight.get("model_name") or "vlm_model_unavailable"),
        )
        if preflight_blocked_execution
        else adapter or build_ai_adapter_from_settings()
    )
    coverage, quality, gate = _suite_config(cases)
    suite = run_benchmark_suite(
        cases,
        selected_adapter,
        coverage_config=coverage,
        quality_config=quality,
        gate_config=gate,
    )

    suite_path = output_dir / "local_vlm_adapter_suite_report.json"
    adapter_path = output_dir / "local_vlm_adapter_report.json"
    _write_json(suite_path, suite)
    _write_json(adapter_path, suite["adapter_benchmark"])

    readiness = evaluate_ai_layer_readiness(
        cases,
        suite["adapter_benchmark"],
        build_default_ai_layer_readiness_policies()["vlm_judgement"],
    )
    readiness_path = output_dir / "local_vlm_layer_readiness.json"
    _write_json(readiness_path, readiness)

    summary = {
        "schema_version": "1.0",
        "benchmark_file": str(benchmark_file),
        "case_count": len(cases),
        "adapter_id": suite["adapter_benchmark"]["adapter_id"],
        "reports": {
            "model_preflight": str(preflight_path),
            "visual_packaging": str(visual_packaging_path),
            "suite": str(suite_path),
            "adapter": str(adapter_path),
            "vlm_readiness": str(readiness_path),
        },
        "results": {
            "model_preflight_ready": preflight["ready_to_benchmark"],
            "model_preflight_kind": (preflight.get("checks") or {}).get("kind"),
            "model_preflight_errors": preflight["errors"],
            "preflight_blocked_execution": preflight_blocked_execution,
            "visual_packaging_passed": visual_packaging["passed"],
            "suite_passed": suite["passed"],
            "adapter_summary": suite["summary"],
            "vlm_ready_for_scoring": readiness["ready_for_scoring"],
            "vlm_readiness_violations": readiness["violations"],
        },
        "production_note": (
            "A passing synthetic VLM adapter benchmark proves only that the configured "
            "adapter can follow the visual task contract on this corpus. Production "
            "scoring still requires the stricter VLM layer readiness policy to pass."
        ),
    }
    summary_path = output_dir / "local_vlm_adapter_benchmark_summary.json"
    _write_json(summary_path, summary)
    return summary


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the configured AI adapter against the local VLM benchmark corpus.",
    )
    parser.add_argument(
        "--benchmark-file",
        default=str(DEFAULT_BENCHMARK_FILE),
        help="Reviewed VLM benchmark JSON file.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where VLM adapter benchmark reports will be written.",
    )
    args = parser.parse_args(argv)
    summary = run(Path(args.benchmark_file), Path(args.output_dir))
    print(json.dumps(summary, indent=2))
    passed = bool(
        summary["results"]["visual_packaging_passed"]
        and summary["results"]["suite_passed"]
    )
    return 0 if passed else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
