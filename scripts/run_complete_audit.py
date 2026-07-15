from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.enums import AuditMode
from app.pipeline.complete_audit import run_complete_audit
from app.pipeline.input_validation import validate_audit_request
from app.storage.artifacts import validate_artifact_manifest


SUCCESS_STATUSES = {"completed", "partial"}


def _count_completed_pages(crawl: dict[str, Any]) -> int:
    return sum(
        1
        for page in crawl.get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    )


def build_cli_summary(requested_url: str, result: dict[str, Any]) -> dict[str, Any]:
    """Return a bounded operational summary without dumping the full audit result."""

    crawl = result.get("crawl") or {}
    report_summary = ((result.get("reports") or {}).get("json") or {}).get("summary") or {}
    crawl_summary = report_summary.get("crawl") or {}
    artifact_manifest = result.get("artifact_manifest") or {}
    artifact_files = artifact_manifest.get("files") or {}

    return {
        "status": result.get("status", "unknown"),
        "audit_id": result.get("audit_id"),
        "requested_url": requested_url,
        "final_url": result.get("url"),
        "error": result.get("error"),
        "crawl": {
            "status": crawl_summary.get("status", crawl.get("status")),
            "stop_reason": crawl_summary.get("stop_reason", crawl.get("stop_reason")),
            "completed_pages": crawl_summary.get(
                "completed_pages",
                _count_completed_pages(crawl),
            ),
            "attempted_pages": crawl_summary.get(
                "attempted_pages",
                len(crawl.get("pages") or []),
            ),
            "discovered_url_count": crawl_summary.get(
                "discovered_url_count",
                crawl.get("discovered_url_count", 0),
            ),
            "errors": crawl_summary.get("errors", len(crawl.get("errors") or [])),
        },
        "artifacts": {
            "artifact_root": artifact_manifest.get("artifact_root"),
            "html_snapshot_count": len(artifact_manifest.get("html_snapshots") or []),
            "text_snapshot_count": len(artifact_manifest.get("text_snapshots") or []),
            "screenshot_count": len(artifact_manifest.get("screenshots") or []),
            "document_count": len(artifact_manifest.get("documents") or []),
            "files": artifact_files,
            "integrity": validate_artifact_manifest(artifact_manifest),
        },
        "report_files": result.get("report_files") or {
            key: value
            for key, value in artifact_files.items()
            if key in {"json_report", "html_report"}
        },
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the single complete GIGW audit pipeline and print a concise JSON "
            "summary of its persisted evidence and reports."
        )
    )
    parser.add_argument("url", help="Public or policy-allowed HTTP(S) URL to audit.")
    parser.add_argument(
        "--audit-mode",
        choices=[mode.value for mode in AuditMode],
        default=AuditMode.READINESS.value,
        help="URL policy context. This does not change the complete audit profile.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="Optional additional directory for exported JSON and HTML reports.",
    )
    return parser


def run_cli(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    audit_mode = AuditMode(args.audit_mode)
    validation = validate_audit_request(args.url, audit_mode)
    if not validation.valid:
        print(
            json.dumps(
                {
                    "status": "invalid_request",
                    "requested_url": args.url,
                    "audit_mode": audit_mode.value,
                    "error": validation.error,
                    "url_policy": validation.url_policy,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 2

    print(
        f"Starting complete audit for {validation.normalized_url}",
        file=sys.stderr,
        flush=True,
    )
    try:
        result = run_complete_audit(
            validation.normalized_url,
            audit_mode=audit_mode,
            output_dir=args.output_dir,
        )
    except Exception as error:  # noqa: BLE001 - CLI must return a stable failure contract.
        print(
            json.dumps(
                {
                    "status": "error",
                    "requested_url": validation.normalized_url,
                    "audit_mode": audit_mode.value,
                    "error": str(error),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 1

    print(json.dumps(build_cli_summary(validation.normalized_url, result), indent=2, ensure_ascii=False))
    return 0 if result.get("status") in SUCCESS_STATUSES else 1


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
