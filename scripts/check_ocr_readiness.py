from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import DEFAULT_DATA_DIR
from app.documents.ocr import check_ocr_readiness


DEFAULT_OUTPUT = DEFAULT_DATA_DIR / "benchmarks" / "ocr_readiness_report.json"


def run(output_path: Path = DEFAULT_OUTPUT) -> dict:
    readiness = check_ocr_readiness().to_dict()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(readiness, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        **readiness,
        "report_path": str(output_path),
    }


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check OCR runtime readiness for GIGW AuditAI.")
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Path where the OCR readiness report JSON should be written.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return a failing exit code if OCR is not ready.",
    )
    args = parser.parse_args(argv)
    report = run(Path(args.output))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.strict and not report["ready_for_ocr"]:
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
