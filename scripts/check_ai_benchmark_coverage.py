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
from app.ai.benchmark_coverage import (  # noqa: E402
    BenchmarkCoverageConfig,
    evaluate_benchmark_coverage,
)


def _set(values: list[str] | None) -> set[str]:
    return {value.strip() for value in values or [] if value.strip()}


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check reviewed AI benchmark corpus coverage."
    )
    parser.add_argument("benchmark_file", help="Path to an AI benchmark JSON file.")
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument("--min-total-cases", type=int, default=1)
    parser.add_argument("--required-clause", action="append")
    parser.add_argument("--required-domain", action="append")
    parser.add_argument("--required-method", action="append")
    parser.add_argument("--required-ai-role", action="append")
    parser.add_argument("--required-expected-status", action="append")
    parser.add_argument("--min-cases-per-clause", type=int)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(
        args.benchmark_file,
        require_reviewed=not args.allow_unreviewed,
        require_candidate=False,
    )
    result = evaluate_benchmark_coverage(
        cases,
        BenchmarkCoverageConfig(
            min_total_cases=args.min_total_cases,
            required_clause_ids=_set(args.required_clause),
            required_domains=_set(args.required_domain),
            required_methods=_set(args.required_method),
            required_ai_roles=_set(args.required_ai_role),
            required_expected_statuses=_set(args.required_expected_status),
            min_cases_per_clause=args.min_cases_per_clause,
            require_all_reviewed=not args.allow_unreviewed,
        ),
    )

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        coverage = result["coverage"]
        print(
            "AI benchmark coverage: "
            f"{coverage['total_cases']} cases, "
            f"{len(coverage['clause_counts'])} clauses, "
            f"{len(coverage['domain_counts'])} domains"
        )
        if result["violations"]:
            print("Coverage violations: " + "; ".join(result["violations"]))

    return 0 if result["passed"] else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
