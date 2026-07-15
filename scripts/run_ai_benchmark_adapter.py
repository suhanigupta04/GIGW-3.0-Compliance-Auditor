from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.benchmark import load_benchmark_cases  # noqa: E402
from app.ai.benchmark_gate import BenchmarkGateConfig, evaluate_benchmark_gate  # noqa: E402
from app.ai.benchmark_runner import run_adapter_benchmark  # noqa: E402
from app.ai.factory import build_ai_adapter_from_settings  # noqa: E402


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the configured AI adapter against reviewed benchmark cases."
    )
    parser.add_argument("benchmark_file", help="Path to a reviewed AI benchmark JSON file.")
    parser.add_argument(
        "--allow-unreviewed",
        action="store_true",
        help="Allow needs_review benchmark seeds for debugging only.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Optional path for the full benchmark report JSON.",
    )
    parser.add_argument(
        "--min-pass-rate",
        type=float,
        default=1.0,
        help="Minimum required pass rate for the adapter benchmark.",
    )
    parser.add_argument(
        "--max-failed-cases",
        type=int,
        default=0,
        help="Maximum allowed failed benchmark cases.",
    )
    parser.add_argument(
        "--max-adapter-errors",
        type=int,
        default=0,
        help="Maximum allowed adapter execution errors.",
    )
    parser.add_argument(
        "--max-validation-errors",
        type=int,
        default=0,
        help="Maximum allowed validation errors.",
    )
    parser.add_argument(
        "--max-evidence-citation-errors",
        type=int,
        default=0,
        help="Maximum allowed evidence-citation errors.",
    )
    parser.add_argument(
        "--max-status-errors",
        type=int,
        help="Optional maximum allowed status mismatch/errors.",
    )
    parser.add_argument(
        "--min-per-clause-pass-rate",
        type=float,
        help="Optional minimum required pass rate for every clause in the benchmark.",
    )
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(
        args.benchmark_file,
        require_reviewed=not args.allow_unreviewed,
        require_candidate=False,
    )
    adapter = build_ai_adapter_from_settings()
    report = run_adapter_benchmark(cases, adapter)
    gate = evaluate_benchmark_gate(
        report,
        BenchmarkGateConfig(
            min_pass_rate=args.min_pass_rate,
            max_failed_cases=args.max_failed_cases,
            max_adapter_errors=args.max_adapter_errors,
            max_validation_errors=args.max_validation_errors,
            max_evidence_citation_errors=args.max_evidence_citation_errors,
            max_status_errors=args.max_status_errors,
            min_per_clause_pass_rate=args.min_per_clause_pass_rate,
        ),
    )
    report["gate"] = gate.to_dict()

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    summary = report["summary"]
    print(
        "AI adapter benchmark: "
        f"{summary['passed_cases']}/{summary['total_cases']} passed "
        f"({summary['pass_rate']:.2%}) using {report['adapter_id']}"
    )
    if summary["failed_case_ids"]:
        print("Failed cases: " + ", ".join(summary["failed_case_ids"]))
    if gate.violations:
        print("Gate violations: " + "; ".join(gate.violations))

    return 0 if gate.passed else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
