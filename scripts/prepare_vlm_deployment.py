from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.adapters import AIAdapter
from app.core.config import DEFAULT_DATA_DIR, AppSettings, get_settings
from scripts.build_local_vlm_benchmark import run as build_vlm_benchmark
from scripts.run_local_vlm_benchmark_adapter import run as run_vlm_adapter_benchmark


DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "benchmarks"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _powershell_commands(
    *,
    settings: AppSettings,
    output_dir: Path,
    readiness_report: str | None,
) -> list[str]:
    endpoint = settings.ai_endpoint_url or "http://127.0.0.1:11434"
    model = settings.ai_model_name or "llava"
    commands = [
        '$env:GIGW_AUDITOR_AI_ADAPTER = "layered_local"',
        f'$env:GIGW_AUDITOR_AI_ENDPOINT_URL = "{endpoint}"',
        f'$env:GIGW_AUDITOR_AI_MODEL = "{model}"',
        (
            ".\\.venv\\Scripts\\python.exe scripts\\prepare_vlm_deployment.py "
            f"--output-dir \"{output_dir}\" --strict"
        ),
    ]
    if readiness_report:
        commands.append(
            f'$env:GIGW_AUDITOR_AI_LAYER_READINESS_REPORT = "{readiness_report}"'
        )
    commands.append(".\\.venv\\Scripts\\python.exe -m streamlit run app\\ui\\dashboard.py")
    return commands


def _blocked_reasons(summary: dict[str, Any]) -> list[str]:
    results = summary.get("results") or {}
    reasons: list[str] = []
    if not results.get("model_preflight_ready"):
        reasons.append("configured_vlm_model_not_ready")
    if results.get("model_preflight_kind") == "provided_test_adapter":
        reasons.append("provided_test_adapter_is_not_a_production_model")
    if not results.get("visual_packaging_passed"):
        reasons.append("visual_benchmark_screenshots_not_packageable")
    if not results.get("suite_passed"):
        reasons.append("vlm_adapter_benchmark_suite_failed")
    if not results.get("vlm_ready_for_scoring"):
        reasons.append("vlm_layer_readiness_gate_failed")
    for violation in results.get("vlm_readiness_violations") or []:
        reasons.append(f"readiness_violation: {violation}")
    for error in results.get("model_preflight_errors") or []:
        reasons.append(f"preflight_error: {error}")
    return list(dict.fromkeys(reasons))


def build_vlm_deployment_gate(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    adapter: AIAdapter | None = None,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    """Build and run the VLM deployment gate without claiming unsupported readiness."""

    output_dir.mkdir(parents=True, exist_ok=True)
    settings = settings or get_settings()
    corpus = build_vlm_benchmark(output_dir)
    benchmark_summary = run_vlm_adapter_benchmark(
        Path(corpus["benchmark_file"]),
        output_dir,
        adapter=adapter,
        settings=settings,
    )
    blocked_reasons = _blocked_reasons(benchmark_summary)
    ready_for_production_scoring = not blocked_reasons
    reports = benchmark_summary.get("reports") or {}
    readiness_report = reports.get("vlm_readiness")
    gate = {
        "schema_version": "1.0",
        "gate_id": "vlm_deployment_gate",
        "ready_for_production_scoring": ready_for_production_scoring,
        "status": "passed" if ready_for_production_scoring else "blocked",
        "output_dir": str(output_dir),
        "configured_adapter": settings.ai_adapter,
        "configured_endpoint": settings.ai_endpoint_url,
        "configured_model": settings.ai_model_name or "llava",
        "benchmark_file": corpus["benchmark_file"],
        "case_count": corpus["case_count"],
        "adapter_id": benchmark_summary.get("adapter_id"),
        "blocked_reasons": blocked_reasons,
        "reports": {
            **reports,
            "deployment_gate": str(output_dir / "vlm_deployment_gate_report.json"),
        },
        "results": benchmark_summary.get("results") or {},
        "powershell_next_commands": _powershell_commands(
            settings=settings,
            output_dir=output_dir,
            readiness_report=readiness_report if ready_for_production_scoring else None,
        ),
        "integrity_note": (
            "This gate allows VLM findings into scoring only after a configured real "
            "VLM endpoint is reachable, benchmark screenshots are packageable, the "
            "reviewed VLM benchmark suite passes, and the VLM layer readiness policy "
            "passes. A provided/static test adapter is intentionally blocked for "
            "production scoring."
        ),
    }
    _write_json(output_dir / "vlm_deployment_gate_report.json", gate)
    return gate


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the VLM deployment readiness gate for GIGW AuditAI.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where VLM benchmark and deployment-gate reports are written.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return a failing exit code unless the configured VLM is production-scoring ready.",
    )
    args = parser.parse_args(argv)
    gate = build_vlm_deployment_gate(Path(args.output_dir))
    print(json.dumps(gate, indent=2, ensure_ascii=False))
    if args.strict and not gate["ready_for_production_scoring"]:
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
