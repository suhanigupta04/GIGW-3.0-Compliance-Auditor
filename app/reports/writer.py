from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


SAFE_NAME_PATTERN = re.compile(r"[^a-zA-Z0-9._-]+")


@dataclass(frozen=True)
class WrittenReports:
    json_path: Path
    html_path: Path

    def to_dict(self) -> dict[str, str]:
        return {
            "json": str(self.json_path),
            "html": str(self.html_path),
        }


def safe_report_stem(url: str | None, fallback: str = "gigw-audit-report") -> str:
    if not url:
        return fallback

    parsed = urlsplit(url)
    source = parsed.hostname or parsed.path or fallback
    source = source.strip().lower().replace(".", "-")
    source = SAFE_NAME_PATTERN.sub("-", source).strip("-._")
    return source or fallback


def write_reports(
    reports: dict[str, Any],
    output_dir: str | Path,
    *,
    report_stem: str,
) -> WrittenReports:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    safe_stem = SAFE_NAME_PATTERN.sub("-", report_stem).strip("-._") or "gigw-audit-report"
    json_path = output_path / f"{safe_stem}.json"
    html_path = output_path / f"{safe_stem}.html"

    json_path.write_text(
        json.dumps(reports.get("json", {}), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    html_path.write_text(str(reports.get("html", "")), encoding="utf-8")

    return WrittenReports(json_path=json_path, html_path=html_path)

