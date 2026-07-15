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
from app.ai.benchmark_contract import validate_benchmark_contract  # noqa: E402


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate internal consistency of reviewed AI benchmark cases."
    )
    parser.add_argument("benchmark_file", help="Path to an AI benchmark JSON file.")
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument(
        "--live-adapter",
        action="store_true",
        help="Allow benchmark cases without stored candidates.",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(
        args.benchmark_file,
        require_reviewed=not args.allow_unreviewed,
        require_candidate=not args.live_adapter,
    )
    result = validate_benchmark_contract(cases)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            "AI benchmark contract: "
            f"{result['case_count'] - result['invalid_case_count']}/"
            f"{result['case_count']} valid"
        )
        if result["invalid_case_ids"]:
            print("Invalid cases: " + ", ".join(result["invalid_case_ids"]))

    return 0 if result["valid"] else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
