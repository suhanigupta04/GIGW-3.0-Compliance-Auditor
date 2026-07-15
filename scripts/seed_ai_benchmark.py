from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ai.benchmark_seed import (  # noqa: E402
    load_ai_task_plan,
    seed_benchmark_cases_from_task_plan,
)


def _clause_set(values: list[str] | None) -> set[str] | None:
    if not values:
        return None
    return {value.strip().upper() for value in values if value.strip()}


def _method_set(values: list[str] | None, visual_only: bool) -> set[str] | None:
    methods = {value.strip().lower() for value in values or [] if value.strip()}
    if visual_only:
        methods.add("vlm")
    return methods or None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Seed review-ready AI benchmark cases from ai_task_plan.json."
    )
    parser.add_argument("task_plan", help="Path to a persisted ai_task_plan.json file.")
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="Path where the benchmark seed JSON should be written.",
    )
    parser.add_argument(
        "--clause",
        action="append",
        help="Limit output to one clause ID. May be provided multiple times.",
    )
    parser.add_argument(
        "--include-blocked",
        action="store_true",
        help="Include tasks that are not ready for AI review.",
    )
    parser.add_argument("--limit", type=int, help="Maximum number of cases to seed.")
    parser.add_argument(
        "--method",
        action="append",
        help="Limit output to one primary method, for example nlp or vlm. May be provided multiple times.",
    )
    parser.add_argument(
        "--visual-only",
        action="store_true",
        help="Shortcut for --method vlm.",
    )
    parser.add_argument(
        "--case-source-type",
        default="audit_task_plan_seed",
        help="Benchmark source type recorded on each seeded case.",
    )
    parser.add_argument(
        "--source-label",
        help="Optional human-readable source label, for example an audit run ID or site label.",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be greater than zero.")

    task_plan = load_ai_task_plan(args.task_plan)
    seeded = seed_benchmark_cases_from_task_plan(
        task_plan,
        clause_ids=_clause_set(args.clause),
        primary_methods=_method_set(args.method, args.visual_only),
        ready_only=not args.include_blocked,
        limit=args.limit,
        case_source_type=args.case_source_type,
        source_label=args.source_label,
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(seeded, indent=2), encoding="utf-8")
    print(f"Seeded {seeded['case_count']} AI benchmark review cases: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
