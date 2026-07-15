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
from app.ai.benchmark_readiness import (  # noqa: E402
    build_default_ai_layer_readiness_policies,
    evaluate_ai_layer_readiness,
    evaluate_default_ai_layer_readiness,
)


AI_LAYER_CHOICES = [
    "rag_mapping",
    "nlp_judgement",
    "vlm_judgement",
    "browser_judgement",
    "accessibility_mapping",
    "document_judgement",
    "all",
]


def _load_json(path: str | None) -> dict | None:
    if not path:
        return None
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return payload


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Check whether an AI layer has enough reviewed benchmark proof "
            "to be treated as scoring-ready."
        )
    )
    parser.add_argument("benchmark_file", help="Path to an AI benchmark JSON file.")
    parser.add_argument(
        "--layer",
        choices=AI_LAYER_CHOICES,
        default="all",
        help="AI layer readiness policy to evaluate.",
    )
    parser.add_argument(
        "--adapter-report",
        help=(
            "Path to adapter benchmark report JSON. For --layer all, this same "
            "report is applied to every layer unless layer-specific reports are supplied."
        ),
    )
    parser.add_argument("--rag-report", help="Adapter report for rag_mapping.")
    parser.add_argument("--nlp-report", help="Adapter report for nlp_judgement.")
    parser.add_argument("--vlm-report", help="Adapter report for vlm_judgement.")
    parser.add_argument("--browser-report", help="Adapter report for browser_judgement.")
    parser.add_argument("--accessibility-report", help="Adapter report for accessibility_mapping.")
    parser.add_argument("--document-report", help="Adapter report for document_judgement.")
    parser.add_argument("-o", "--output", help="Optional path to write readiness JSON.")
    parser.add_argument("--json", action="store_true", help="Print full readiness JSON.")
    args = parser.parse_args(argv)

    cases = load_benchmark_cases(
        args.benchmark_file,
        require_reviewed=False,
        require_candidate=False,
    )
    common_report = _load_json(args.adapter_report)
    policies = build_default_ai_layer_readiness_policies()

    if args.layer == "all":
        reports = {
            "rag_mapping": _load_json(args.rag_report) or common_report,
            "nlp_judgement": _load_json(args.nlp_report) or common_report,
            "vlm_judgement": _load_json(args.vlm_report) or common_report,
            "browser_judgement": _load_json(args.browser_report) or common_report,
            "accessibility_mapping": _load_json(args.accessibility_report) or common_report,
            "document_judgement": _load_json(args.document_report) or common_report,
        }
        result = evaluate_default_ai_layer_readiness(cases, reports)
        ready = bool(result["ready_for_scoring"])
    else:
        report_by_layer = {
            "rag_mapping": _load_json(args.rag_report),
            "nlp_judgement": _load_json(args.nlp_report),
            "vlm_judgement": _load_json(args.vlm_report),
            "browser_judgement": _load_json(args.browser_report),
            "accessibility_mapping": _load_json(args.accessibility_report),
            "document_judgement": _load_json(args.document_report),
        }
        report = report_by_layer[args.layer] or common_report
        result = evaluate_ai_layer_readiness(cases, report, policies[args.layer])
        ready = bool(result["ready_for_scoring"])

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(result, indent=2))
    elif args.layer == "all":
        summary = result["summary"]
        print(
            "AI layer readiness: "
            f"{summary['ready_layer_count']}/{summary['layer_count']} layers ready"
        )
        if summary["blocked_layer_ids"]:
            print("Blocked layers: " + ", ".join(summary["blocked_layer_ids"]))
    else:
        print(
            f"AI layer readiness for {args.layer}: "
            + ("ready" if ready else "blocked")
        )
        if result["violations"]:
            print("Violations: " + "; ".join(result["violations"]))

    return 0 if ready else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
