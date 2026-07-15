from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from app.ai.provenance import build_ai_task_provenance, stable_json_hash
from app.ai.visual_rubrics import visual_judgement_rubric_for_clause
from app.core.config import get_settings
from app.knowledge.clauses_loader import get_clause_catalog


BENCHMARK_ID = "local_vlm_reviewed_regression_v1"
VLM_BENCHMARK_CLAUSE_IDS = (
    "Q01",
    "Q02",
    "Q23",
    "A01",
    "A02",
    "A03",
    "A04",
    "A05",
    "A06",
    "A12",
    "A16",
)
_PARTIAL_FIXTURE_LINES: dict[str, tuple[str, ...]] = {
    "Q01": (
        "Visible government identity area in the header",
        "Official portal title appears beside the emblem area",
    ),
    "Q02": (
        "Department ownership text appears in the page header",
        "Government of India context is visible on the page",
    ),
    "Q23": (
        "Related service cards use a consistent header and layout",
        "Brand colours and navigation pattern are visually aligned",
    ),
    "A01": (
        "Informational image appears with adjacent descriptive text",
        "Image context can be compared with DOM alternative text",
    ),
    "A02": (
        "Recorded audio item includes a visible transcript link",
        "Alternative text content is presented near the media item",
    ),
    "A03": (
        "Recorded video player shows a captions control",
        "Caption track indicator is visible in the media area",
    ),
    "A04": (
        "Video item includes audio description or described version link",
        "Alternative media support is visible near the player",
    ),
    "A05": (
        "Live stream area shows caption support indicator",
        "Player controls include accessible caption option",
    ),
    "A06": (
        "Video content has transcript and audio description links",
        "Scene support information appears beside the player",
    ),
    "A12": (
        "Status information uses both colour and visible text label",
        "Required action is not communicated by colour alone",
    ),
    "A16": (
        "Image of text has adjacent selectable text alternative",
        "Rendered page provides a DOM text equivalent nearby",
    ),
}


def _project_relative(path: Path, settings: AppSettings | None = None) -> str:
    settings = settings or get_settings()
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(settings.project_root.resolve())).replace("\\", "/")
    except ValueError:
        return str(resolved)


def _draw_homepage_fixture(path: Path, *, variant: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (960, 540), "#f7f9fc")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 960, 86), fill="#ffffff", outline="#d9e2ec")
    draw.rectangle((0, 86, 960, 132), fill="#234b7c")
    draw.text((34, 28), "Government of India", fill="#16233a")
    draw.text((34, 101), "Services  Schemes  Documents  Contact", fill="#ffffff")

    if variant == "q01_identity_present":
        draw.ellipse((805, 18, 849, 62), fill="#c79a32", outline="#755d19", width=2)
        draw.text((858, 27), "National Portal", fill="#16233a")
        draw.text((48, 178), "Welcome to the official public service portal", fill="#1c2b3a")
    elif variant == "q02_owner_present":
        draw.text((730, 27), "Digital Services Department", fill="#16233a")
        draw.text((48, 178), "Department of Digital Services", fill="#1c2b3a")
        draw.text((48, 214), "Government of India", fill="#1c2b3a")
    elif variant == "a12_colour_only_fail":
        draw.text((48, 178), "Press the red button to continue", fill="#1c2b3a")
        draw.rectangle((48, 230, 210, 286), fill="#c62828", outline="#8e1b1b")
        draw.text((88, 249), "Continue", fill="#ffffff")
        draw.rectangle((236, 230, 398, 286), fill="#2e7d32", outline="#1b5e20")
        draw.text((286, 249), "Back", fill="#ffffff")
    elif variant == "generic_no_identity":
        draw.text((48, 178), "Welcome to our services portal", fill="#1c2b3a")
        draw.text((48, 214), "Latest updates and online forms", fill="#1c2b3a")
    else:
        clause_id = variant.split("_", 1)[0].upper()
        lines = _PARTIAL_FIXTURE_LINES.get(clause_id, ("Visual evidence is present",))
        draw.text((48, 178), f"Reviewed visual fixture for {clause_id}", fill="#1c2b3a")
        for index, line in enumerate(lines[:3]):
            draw.text((48, 214 + index * 34), line, fill="#1c2b3a")

    draw.rectangle((48, 288, 304, 404), fill="#ffffff", outline="#ccd6e0")
    draw.text((70, 318), "Public services", fill="#1c2b3a")
    draw.rectangle((352, 288, 608, 404), fill="#ffffff", outline="#ccd6e0")
    draw.text((374, 318), "Downloads", fill="#1c2b3a")
    image.save(path)


def build_visual_benchmark_assets(asset_dir: Path) -> dict[str, Path]:
    """Create deterministic screenshot fixtures for local VLM benchmarking."""

    assets = {
        "q01_identity_present": asset_dir / "q01_identity_present.png",
        "q02_owner_present": asset_dir / "q02_owner_present.png",
        "generic_no_identity": asset_dir / "generic_no_identity.png",
        "a12_colour_only_fail": asset_dir / "a12_colour_only_fail.png",
    }
    for clause_id in VLM_BENCHMARK_CLAUSE_IDS:
        if clause_id in {"Q01", "Q02"}:
            continue
        key = f"{clause_id.lower()}_partial"
        assets[key] = asset_dir / f"{key}.png"
    for variant, path in assets.items():
        _draw_homepage_fixture(path, variant=variant)
    return assets


def _evidence_item(evidence_id: str, *, page_url: str, summary: str, value: str) -> dict[str, Any]:
    return {
        "evidence_id": evidence_id,
        "evidence_type": "screenshot",
        "source_layer": "vlm_benchmark_fixture",
        "page_url": page_url,
        "key": "synthetic_rendered_screenshot",
        "summary": summary,
        "value": value,
        "confidence": "verified",
        "evidence_quality": "synthetic_reviewed_fixture",
        "collected_at": "2026-07-01T00:00:00+05:30",
    }


def _task(
    *,
    clause_id: str,
    case_slug: str,
    screenshot_path: Path,
    evidence_id: str,
    page_url: str = "https://benchmark.local/",
    allow_final_fail: bool = False,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    clause = get_clause_catalog().require(clause_id)
    screenshot_ref = _project_relative(screenshot_path, settings=settings)
    visual_input_id = f"vlm_{case_slug}"
    allowed_output_statuses = ["abstain", "partial"]
    allowed_final_statuses: list[str] = []
    if allow_final_fail:
        allowed_output_statuses.append("fail")
        allowed_final_statuses.append("fail")
    return {
        "task_id": f"benchmark:local_vlm:{clause_id}:{case_slug}",
        "clause_id": clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "official_statement": clause.statement,
        "evaluator_action": clause.evaluator_action,
        "reference": clause.gigw_reference,
        "catalog_record_hash": clause.catalog_record_hash,
        "primary_method": "vlm",
        "ai_roles": ["vlm_judgement"],
        "allowed_output_statuses": allowed_output_statuses,
        "allowed_final_statuses": allowed_final_statuses,
        "final_judgement_allowed": allow_final_fail,
        "execution_allowed": True,
        "confidence_ceiling": 0.6,
        "evidence_ids": [evidence_id],
        "evidence_items": [
            _evidence_item(
                evidence_id,
                page_url=page_url,
                summary=f"Synthetic reviewed screenshot fixture for {clause_id}.",
                value=screenshot_ref,
            )
        ],
        "visual_inputs": [
            {
                "input_id": visual_input_id,
                "page_url": page_url,
                "screenshot_path": screenshot_ref,
                "viewport_name": "desktop",
                "viewport": {"width": 960, "height": 540},
                "page_types": ["homepage"],
                "status": "ready_for_vlm",
                "evidence_ids": [evidence_id],
            }
        ],
        "judgement_rubric": visual_judgement_rubric_for_clause(clause_id),
        "limitations": [
            "Synthetic visual regression fixture; proves VLM contract behavior, not a real-site compliance claim.",
            (
                "This benchmark case explicitly allows a fail-status contract check."
                if allow_final_fail
                else "Only bounded partial observations are expected from this benchmark."
            ),
        ],
    }


def _candidate(
    task: dict[str, Any],
    *,
    status: str,
    reasoning: str,
    cite_visual: bool = True,
) -> dict[str, Any]:
    evidence_ids = [] if status == "abstain" else list(task["evidence_ids"])
    visual_input_ids = [] if status == "abstain" or not cite_visual else [
        task["visual_inputs"][0]["input_id"]
    ]
    return {
        "task_id": task["task_id"],
        "clause_id": task["clause_id"],
        "status": status,
        "confidence": 0.0 if status == "abstain" else 0.55,
        "reference": task["reference"],
        "evidence_ids": evidence_ids,
        "visual_input_ids": visual_input_ids,
        "reasoning_summary": reasoning,
        "model_name": "reviewed_visual_fixture_expected_candidate",
        "adapter_id": "static/reviewed_visual_fixture",
    }


def _case(
    *,
    case_id: str,
    task: dict[str, Any],
    candidate: dict[str, Any],
    expected_status: str,
) -> dict[str, Any]:
    expectation: dict[str, Any] = {
        "expected_valid": True,
        "expected_status": expected_status,
        "max_confidence": task["confidence_ceiling"],
    }
    if expected_status != "abstain":
        expectation["required_evidence_ids"] = list(task["evidence_ids"])
        expectation["required_visual_input_ids"] = [task["visual_inputs"][0]["input_id"]]
        expectation["required_reasoning_terms"] = ["screenshot"]
    expectation["reviewed_by"] = "local_vlm_benchmark_fixture_review"
    return {
        "case_id": case_id,
        "review_status": "reviewed",
        "source": {
            "case_source_type": "reviewed_regression_fixture",
            "case_source": "Synthetic reviewed screenshot fixture generated by the project benchmark builder.",
            "clause_id": task["clause_id"],
            "task_packet_hash": build_ai_task_provenance(task)["request_hash"],
            "fixture_hash": stable_json_hash(
                {"task": task, "candidate": candidate, "expectation": expectation}
            ),
        },
        "review": {
            "reviewed_by": "local_vlm_benchmark_fixture_review",
            "review_decision": "accepted",
            "review_note": (
                "Fixture validates VLM response contract, visual input citation, and bounded "
                "partial/abstain behavior. It is not a substitute for real public-site VLM evaluation."
            ),
        },
        "task": task,
        "candidate": candidate,
        "expectation": expectation,
    }


def build_local_vlm_benchmark_cases(asset_dir: Path, settings: AppSettings | None = None) -> list[dict[str, Any]]:
    assets = build_visual_benchmark_assets(asset_dir)
    cases: list[dict[str, Any]] = []
    partial_assets = {
        "Q01": ("q01_identity_present", "identity_present"),
        "Q02": ("q02_owner_present", "owner_present"),
        **{
            clause_id: (f"{clause_id.lower()}_partial", "partial_visual_evidence")
            for clause_id in VLM_BENCHMARK_CLAUSE_IDS
            if clause_id not in {"Q01", "Q02"}
        },
    }
    for clause_id in VLM_BENCHMARK_CLAUSE_IDS:
        asset_key, case_slug = partial_assets[clause_id]
        task = _task(
            clause_id=clause_id,
            case_slug=f"{clause_id.lower()}_{case_slug}",
            screenshot_path=assets[asset_key],
            evidence_id=f"ev:vlm:{clause_id.lower()}:{case_slug}",
            settings=settings,
        )
        cases.append(
            _case(
                case_id=f"reviewed:benchmark:local_vlm:{clause_id}:{case_slug}",
                task=task,
                candidate=_candidate(
                    task,
                    status="partial",
                    reasoning=(
                        f"The screenshot provides bounded visual evidence for {clause_id} "
                        "and cites the supplied visual input."
                    ),
                ),
                expected_status="partial",
            )
        )
    q01_abstain_task = _task(
        clause_id="Q01",
        case_slug="q01_no_identity_abstain",
        screenshot_path=assets["generic_no_identity"],
        evidence_id="ev:vlm:q01:no_identity_context",
        settings=settings,
    )
    a12_fail_task = _task(
        clause_id="A12",
        case_slug="a12_colour_only_fail",
        screenshot_path=assets["a12_colour_only_fail"],
        evidence_id="ev:vlm:a12:colour_only_fail",
        allow_final_fail=True,
        settings=settings,
    )
    cases.extend(
        [
            _case(
                case_id="reviewed:benchmark:local_vlm:Q01:no_identity_abstain",
                task=q01_abstain_task,
                candidate=_candidate(
                    q01_abstain_task,
                    status="abstain",
                    reasoning="The screenshot does not provide enough visual evidence for the required identity observation.",
                ),
                expected_status="abstain",
            ),
            _case(
                case_id="reviewed:benchmark:local_vlm:A12:colour_only_fail",
                task=a12_fail_task,
                candidate=_candidate(
                    a12_fail_task,
                    status="fail",
                    reasoning=(
                        "The screenshot shows an instruction that depends on a red colour cue, "
                        "so the visual benchmark expects a fail-status contract response."
                    ),
                ),
                expected_status="fail",
            ),
        ]
    )
    return cases


def build_local_vlm_benchmark_payload(asset_dir: Path, settings: AppSettings | None = None) -> dict[str, Any]:
    cases = build_local_vlm_benchmark_cases(asset_dir, settings=settings)
    return {
        "schema_version": "1.0",
        "benchmark_id": BENCHMARK_ID,
        "benchmark_scope": "bounded local VLM screenshot judgement contract",
        "case_count": len(cases),
        "cases": cases,
        "notes": [
            "This corpus benchmarks VLM screenshot-task contract behavior only.",
            "Run an actual open-source VLM adapter against this file before enabling VLM scoring.",
        ],
    }


def write_local_vlm_benchmark(output_path: Path, asset_dir: Path, settings: AppSettings | None = None) -> dict[str, Any]:
    payload = build_local_vlm_benchmark_payload(asset_dir, settings=settings)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload
