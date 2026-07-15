from __future__ import annotations

from collections import Counter
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


def _visual_clause_targets(matrix: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    matrix = matrix or load_automation_matrix()
    catalog = get_clause_catalog()
    targets: list[dict[str, Any]] = []
    for entry in matrix.get("entries", []):
        channels = entry.get("evidence_channels") or []
        if entry.get("primary_method") != "vlm" and "visual_model_output" not in channels:
            continue
        clause_id = str(entry.get("clause_id") or "")
        clause = catalog.get(clause_id)
        targets.append(
            {
                "clause_id": clause_id,
                "domain": clause.domain.value if clause else None,
                "title": clause.title if clause else None,
                "required_evidence": list(entry.get("required_evidence") or []),
                "confidence_ceiling": entry.get("confidence_ceiling"),
            }
        )
    return targets


def build_vlm_screenshot_manifest(
    rendered_pages: list[dict[str, Any]] | None,
    render_target_manifest: dict[str, Any] | None = None,
    matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the visual-model input manifest from rendered screenshot evidence."""

    visual_targets = _visual_clause_targets(matrix)
    rendered_pages = [page for page in rendered_pages or [] if isinstance(page, dict)]
    targets_by_url = {
        target.get("url"): target
        for target in (render_target_manifest or {}).get("targets", [])
        if isinstance(target, dict)
    }
    screenshot_inputs: list[dict[str, Any]] = []

    def add_input(
        page: dict[str, Any],
        screenshot_path: str,
        index: int,
        viewport_name: str,
        viewport: dict[str, Any],
        target_context: dict[str, Any],
    ) -> None:
        screenshot_inputs.append(
            {
                "input_id": f"vlm_input_{index:03d}",
                "page_url": page.get("final_url") or page.get("requested_url"),
                "screenshot_path": screenshot_path,
                "viewport_name": viewport_name,
                "viewport": viewport,
                "render_status": page.get("status"),
                "browser_engine": str((page.get("diagnostics") or {}).get("renderer") or "").removeprefix("playwright."),
                "page_title": page.get("title") or target_context.get("page_title"),
                "page_types": target_context.get("page_types") or [],
                "target_reasons": target_context.get("target_reasons") or [],
                "visual_clause_targets": visual_targets,
                "status": "ready_for_vlm",
            }
        )

    for index, page in enumerate(rendered_pages, start=1):
        screenshot_path = page.get("screenshot_path")
        page_url = page.get("final_url") or page.get("requested_url")
        target_context = targets_by_url.get(page_url) or {}
        if screenshot_path:
            add_input(page, screenshot_path, len(screenshot_inputs) + 1, "desktop", page.get("viewport") or {}, target_context)
        for snapshot in page.get("responsive_snapshots") or []:
            responsive_path = snapshot.get("screenshot_path")
            if responsive_path:
                add_input(
                    page,
                    responsive_path,
                    len(screenshot_inputs) + 1,
                    str(snapshot.get("name") or "responsive"),
                    snapshot.get("viewport") or {},
                    target_context,
                )

    page_type_counts = Counter(
        page_type
        for screenshot in screenshot_inputs
        for page_type in screenshot.get("page_types", [])
    )
    return {
        "schema_version": "1.0",
        "status": "ready" if screenshot_inputs else "missing_screenshots",
        "screenshot_input_count": len(screenshot_inputs),
        "visual_clause_count": len(visual_targets),
        "visual_clause_ids": [target["clause_id"] for target in visual_targets],
        "screenshot_inputs": screenshot_inputs,
        "summary": {
            "page_type_counts": dict(page_type_counts),
            "manifest_note": (
                "This manifest is the public website visual-evidence input set for "
                "future VLM checks. It records screenshots and target clauses; it "
                "does not contain model judgements yet."
            ),
        },
    }
