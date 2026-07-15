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
from app.ai.benchmark_coverage import BenchmarkCoverageConfig  # noqa: E402
from app.ai.benchmark_gate import BenchmarkGateConfig  # noqa: E402
from app.ai.benchmark_quality import BenchmarkQualityConfig  # noqa: E402
from app.ai.benchmark_suite import run_benchmark_suite  # noqa: E402
from app.ai.factory import build_ai_adapter_from_settings  # noqa: E402


def _set(values: list[str] | None) -> set[str]:
    return {value.strip() for value in values or [] if value.strip()}


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the complete AI benchmark validation and adapter gate suite."
    )
    parser.add_argument("benchmark_file", help="Path to a reviewed AI benchmark JSON file.")
    parser.add_argument("-o", "--output", help="Optional path for the suite report JSON.")
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument("--min-total-cases", type=int, default=1)
    parser.add_argument("--required-clause", action="append")
    parser.add_argument("--required-domain", action="append")
    parser.add_argument("--required-method", action="append")
    parser.add_argument("--required-ai-role", action="append")
    parser.add_argument("--required-expected-status", action="append")
    parser.add_argument("--min-cases-per-clause", type=int)
    parser.add_argument("--min-pass-rate", type=float, default=1.0)
    parser.add_argument("--max-failed-cases", type=int, default=0)
    parser.add_argument("--max-adapter-errors", type=int, default=0)
    parser.add_argument("--max-validation-errors", type=int, default=0)
    parser.add_argument("--max-evidence-citation-errors", type=int, default=0)
    parser.add_argument("--max-status-errors", type=int)
    parser.add_argument("--min-per-clause-pass-rate", type=float)
    parser.add_argument("--require-case-source", action="store_true")
    parser.add_argument("--require-task-hash", action="store_true")
    parser.add_argument("--require-expected-reviewer", action="store_true")
    parser.add_argument("--allowed-source-type", action="append")
    parser.add_argument("--min-reviewed-case-ratio", type=float, default=0.0)
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(
        args.benchmark_file,
        require_reviewed=not args.allow_unreviewed,
        require_candidate=False,
    )
    adapter = build_ai_adapter_from_settings()
    suite = run_benchmark_suite(
        cases,
        adapter,
        coverage_config=BenchmarkCoverageConfig(
            min_total_cases=args.min_total_cases,
            required_clause_ids=_set(args.required_clause),
            required_domains=_set(args.required_domain),
            required_methods=_set(args.required_method),
            required_ai_roles=_set(args.required_ai_role),
            required_expected_statuses=_set(args.required_expected_status),
            min_cases_per_clause=args.min_cases_per_clause,
            require_all_reviewed=not args.allow_unreviewed,
        ),
        gate_config=BenchmarkGateConfig(
            min_pass_rate=args.min_pass_rate,
            max_failed_cases=args.max_failed_cases,
            max_adapter_errors=args.max_adapter_errors,
            max_validation_errors=args.max_validation_errors,
            max_evidence_citation_errors=args.max_evidence_citation_errors,
            max_status_errors=args.max_status_errors,
            min_per_clause_pass_rate=args.min_per_clause_pass_rate,
        ),
        quality_config=BenchmarkQualityConfig(
            require_case_source=args.require_case_source,
            require_task_hash=args.require_task_hash,
            require_expected_reviewer=args.require_expected_reviewer,
            allowed_source_types=_set(args.allowed_source_type),
            min_reviewed_case_ratio=args.min_reviewed_case_ratio,
        ),
    )

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(suite, indent=2), encoding="utf-8")

    summary = suite["summary"]
    print(
        "AI benchmark suite: "
        f"contract={'pass' if summary['contract_valid'] else 'fail'}, "
        f"coverage={'pass' if summary['coverage_passed'] else 'fail'}, "
        f"quality={'pass' if summary['quality_passed'] else 'fail'}, "
        f"adapter_gate={'pass' if summary['adapter_gate_passed'] else 'fail'}, "
        f"pass_rate={summary['benchmark_pass_rate']:.2%}"
    )
    if summary["failed_case_ids"]:
        print("Failed cases: " + ", ".join(summary["failed_case_ids"]))
    return 0 if suite["passed"] else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
