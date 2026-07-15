from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_contract import validate_benchmark_contract
from app.ai.visual_benchmark_fixtures import BENCHMARK_ID, write_local_vlm_benchmark
from app.core.config import DEFAULT_DATA_DIR


DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "benchmarks"


def run(output_dir: Path = DEFAULT_OUTPUT_DIR, settings: AppSettings | None = None) -> dict:
    output_path = output_dir / f"{BENCHMARK_ID}.json"
    asset_dir = output_dir / "visual_assets"
    payload = write_local_vlm_benchmark(output_path, asset_dir, settings=settings)
    cases = load_benchmark_cases(
        output_path,
        require_reviewed=True,
        require_candidate=True,
    )
    contract = validate_benchmark_contract(cases)
    summary = {
        "schema_version": "1.0",
        "benchmark_file": str(output_path),
        "asset_dir": str(asset_dir),
        "case_count": payload["case_count"],
        "contract_valid": contract["valid"],
        "invalid_case_ids": contract["invalid_case_ids"],
        "production_note": (
            "This builds a reviewed synthetic VLM benchmark corpus. It does not run "
            "a VLM by itself. Use run_ai_benchmark_suite.py with an Ollama vision "
            "adapter to benchmark an actual open-source visual model."
        ),
    }
    summary_path = output_dir / "local_vlm_benchmark_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build reviewed local VLM screenshot benchmark fixtures.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where VLM benchmark corpus and screenshot assets will be written.",
    )
    args = parser.parse_args(argv)
    summary = run(Path(args.output_dir))
    print(json.dumps(summary, indent=2))
    return 0 if summary["contract_valid"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
