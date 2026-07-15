from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from app.core.config import get_settings

DEFAULT_ARTIFACT_ROOT = get_settings().artifact_root
SAFE_NAME_PATTERN = re.compile(r"[^a-zA-Z0-9._-]+")


def _safe_name(value: str, fallback: str) -> str:
    candidate = SAFE_NAME_PATTERN.sub("-", value.strip().lower()).strip("-._")
    return candidate or fallback


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _utf8_bytes(value: str) -> bytes:
    return value.encode("utf-8")


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _browser_engine_metadata(page: dict[str, Any]) -> dict[str, str]:
    renderer = str((page.get("diagnostics") or {}).get("renderer") or "")
    engine = renderer.removeprefix("playwright.")
    return {"browser_engine": engine} if engine else {}


def validate_artifact_manifest(manifest: dict[str, Any] | None) -> dict[str, Any]:
    """Verify that declared artifacts exist and snapshot hashes match persisted bytes."""

    manifest = manifest or {}
    missing: list[dict[str, Any]] = []
    hash_mismatches: list[dict[str, Any]] = []
    checked_snapshot_count = 0
    checked_file_count = 0

    for group in ("html_snapshots", "text_snapshots", "screenshots", "documents"):
        for item in manifest.get(group) or []:
            if not isinstance(item, dict):
                continue
            raw_path = item.get("path")
            if not raw_path:
                continue
            checked_snapshot_count += 1
            path = Path(str(raw_path))
            if not path.is_file():
                missing.append({"group": group, "path": str(path)})
                continue
            expected_hash = item.get("sha256")
            if expected_hash and _sha256_file(path) != expected_hash:
                hash_mismatches.append({"group": group, "path": str(path)})

    for name, raw_path in (manifest.get("files") or {}).items():
        checked_file_count += 1
        path = Path(str(raw_path))
        if not path.is_file():
            missing.append({"group": "files", "name": str(name), "path": str(path)})
            continue
        expected_hash = (manifest.get("file_hashes") or {}).get(str(name))
        if expected_hash and _sha256_file(path) != expected_hash:
            hash_mismatches.append({"group": "files", "name": str(name), "path": str(path)})

    valid = not missing and not hash_mismatches
    return {
        "schema_version": "1.0",
        "valid": valid,
        "checked_snapshot_count": checked_snapshot_count,
        "checked_file_count": checked_file_count,
        "missing_count": len(missing),
        "hash_mismatch_count": len(hash_mismatches),
        "missing": missing,
        "hash_mismatches": hash_mismatches,
        "integrity_note": (
            "Snapshot hashes are verified against persisted bytes. Declared manifest "
            "files without recorded hashes are checked for existence."
        ),
    }


@dataclass
class AuditArtifactManifest:
    audit_id: str
    artifact_root: str
    html_snapshots: list[dict[str, Any]] = field(default_factory=list)
    text_snapshots: list[dict[str, Any]] = field(default_factory=list)
    screenshots: list[dict[str, Any]] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    file_hashes: dict[str, str] = field(default_factory=dict)

    def add_file(self, name: str, path: str | Path, *, record_hash: bool = True) -> None:
        file_path = Path(path)
        self.files[name] = str(file_path)
        if not record_hash:
            self.file_hashes.pop(name, None)
            return
        digest = _sha256_file(file_path)
        if digest:
            self.file_hashes[name] = digest

    def to_dict(self) -> dict[str, Any]:
        return {
            "audit_id": self.audit_id,
            "artifact_root": self.artifact_root,
            "html_snapshots": self.html_snapshots,
            "text_snapshots": self.text_snapshots,
            "screenshots": self.screenshots,
            "documents": self.documents,
            "files": self.files,
            "file_hashes": self.file_hashes,
            "artifact_note": (
                "Artifacts preserve raw and rendered evidence outside the report body "
                "so findings can be reproduced and future AI/VLM checks can cite inputs."
            ),
        }


class AuditArtifactStore:
    """Filesystem store for reproducible audit evidence artifacts."""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root_dir = Path(root_dir or get_settings().artifact_root)

    def run_dir(self, audit_id: str) -> Path:
        path = self.root_dir / _safe_name(audit_id, "audit-run")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def html_dir(self, audit_id: str) -> Path:
        path = self.run_dir(audit_id) / "html"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def screenshot_dir(self, audit_id: str) -> Path:
        path = self.run_dir(audit_id) / "screenshots"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def text_dir(self, audit_id: str) -> Path:
        path = self.run_dir(audit_id) / "text"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def reports_dir(self, audit_id: str) -> Path:
        path = self.run_dir(audit_id) / "reports"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def documents_dir(self, audit_id: str) -> Path:
        path = self.run_dir(audit_id) / "documents"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def write_json(self, audit_id: str, relative_name: str, payload: Any) -> Path:
        path = self.run_dir(audit_id) / relative_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_utf8_bytes(json.dumps(payload, indent=2, ensure_ascii=False)))
        return path

    def write_text(self, audit_id: str, relative_name: str, text: str) -> Path:
        path = self.run_dir(audit_id) / relative_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_utf8_bytes(text))
        return path

    def write_crawl_html_snapshots(self, audit_id: str, crawl_result: Any) -> list[dict[str, Any]]:
        snapshots: list[dict[str, Any]] = []
        html_dir = self.html_dir(audit_id)
        for index, page in enumerate(getattr(crawl_result, "pages", []) or [], start=1):
            html = getattr(page, "html", None)
            if not html:
                continue
            page_url = getattr(page, "final_url", None) or getattr(page, "requested_url", None) or ""
            digest = _sha256_text(page_url or f"page-{index}")[:16]
            path = html_dir / f"{index:03d}_{digest}.html"
            html_bytes = _utf8_bytes(html)
            path.write_bytes(html_bytes)
            snapshots.append(
                {
                    "page_url": page_url,
                    "path": str(path),
                    "sha256": hashlib.sha256(html_bytes).hexdigest(),
                    "bytes": len(html_bytes),
                    "page_index": index,
                }
            )
            page.html = None
        return snapshots

    def write_crawl_text_snapshots(
        self,
        audit_id: str,
        crawl_result: Any,
        max_chars_per_page: int = 200_000,
    ) -> list[dict[str, Any]]:
        snapshots: list[dict[str, Any]] = []
        text_dir = self.text_dir(audit_id)
        for index, page in enumerate(getattr(crawl_result, "pages", []) or [], start=1):
            html = getattr(page, "html", None)
            if not html:
                continue
            page_url = getattr(page, "final_url", None) or getattr(page, "requested_url", None) or ""
            text = " ".join(BeautifulSoup(html, "html.parser").get_text(" ", strip=True).split())
            if not text:
                continue
            truncated = len(text) > max_chars_per_page
            bounded_text = text[:max_chars_per_page]
            digest = _sha256_text(page_url or f"page-{index}")[:16]
            path = text_dir / f"{index:03d}_{digest}.txt"
            text_bytes = _utf8_bytes(bounded_text)
            path.write_bytes(text_bytes)
            snapshots.append(
                {
                    "page_url": page_url,
                    "path": str(path),
                    "sha256": hashlib.sha256(text_bytes).hexdigest(),
                    "characters": len(bounded_text),
                    "source_characters": len(text),
                    "truncated": truncated,
                    "page_index": index,
                }
            )
        return snapshots

    def collect_screenshots(self, rendered_pages: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        screenshots: list[dict[str, Any]] = []
        for index, page in enumerate(rendered_pages or [], start=1):
            screenshot_path = page.get("screenshot_path")
            if screenshot_path:
                path = Path(screenshot_path)
                screenshots.append(
                    {
                        "page_url": page.get("final_url") or page.get("requested_url"),
                        "path": str(path),
                        "exists": path.exists(),
                        "bytes": path.stat().st_size if path.exists() else None,
                        "sha256": _sha256_file(path),
                        "page_index": index,
                        **_browser_engine_metadata(page),
                    }
                )
            for responsive_index, responsive in enumerate(page.get("responsive_snapshots") or [], start=1):
                responsive_path = responsive.get("screenshot_path")
                if not responsive_path:
                    continue
                path = Path(responsive_path)
                screenshots.append(
                    {
                        "page_url": page.get("final_url") or page.get("requested_url"),
                        "path": str(path),
                        "exists": path.exists(),
                        "bytes": path.stat().st_size if path.exists() else None,
                        "sha256": _sha256_file(path),
                        "page_index": index,
                        "responsive_index": responsive_index,
                        "viewport_name": responsive.get("name"),
                        "viewport": responsive.get("viewport"),
                        **_browser_engine_metadata(page),
                    }
                )
            for scenario_index, scenario in enumerate(page.get("browser_scenarios") or [], start=1):
                scenario_path = scenario.get("screenshot_path")
                if not scenario_path:
                    continue
                path = Path(scenario_path)
                screenshots.append(
                    {
                        "page_url": page.get("final_url") or page.get("requested_url"),
                        "path": str(path),
                        "exists": path.exists(),
                        "bytes": path.stat().st_size if path.exists() else None,
                        "sha256": _sha256_file(path),
                        "page_index": index,
                        "scenario_index": scenario_index,
                        "scenario_name": scenario.get("name"),
                        "related_gigw_clauses": scenario.get("related_gigw_clauses") or [],
                        **_browser_engine_metadata(page),
                    }
                )
        return screenshots
