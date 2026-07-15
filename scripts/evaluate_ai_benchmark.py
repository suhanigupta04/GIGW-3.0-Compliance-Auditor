from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.benchmark import (  # noqa: E402
    evaluate_benchmark_cases,
    load_benchmark_cases,
    summarize_benchmark_results,
)


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate reviewed AI benchmark cases against the AI validator."
    )
    parser.add_argument("benchmark_file", help="Path to a JSON benchmark file.")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full machine-readable benchmark results.",
    )
    parser.add_argument(
        "--allow-unreviewed",
        action="store_true",
        help="Allow needs_review benchmark seeds for debugging only.",
    )
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(
        args.benchmark_file,
        require_reviewed=not args.allow_unreviewed,
    )
    results = evaluate_benchmark_cases(cases)
    summary = summarize_benchmark_results(results)

    if args.json:
        print(
            json.dumps(
                {
                    "summary": summary,
                    "results": [result.to_dict() for result in results],
                },
                indent=2,
            )
        )
    else:
        print(
            "AI benchmark: "
            f"{summary['passed_cases']}/{summary['total_cases']} passed "
            f"({summary['pass_rate']:.2%})"
        )
        if summary["failed_case_ids"]:
            print("Failed cases: " + ", ".join(summary["failed_case_ids"]))

    return 0 if summary["failed_cases"] == 0 else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
