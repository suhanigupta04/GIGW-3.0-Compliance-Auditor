from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.adapters import AIAdapter
from app.core.config import DEFAULT_DATA_DIR, AppSettings
from scripts.build_local_vlm_benchmark import run as build_vlm_benchmark
from scripts.run_local_accessibility_benchmarks import run as run_local_accessibility_benchmarks
from scripts.run_local_ai_benchmarks import run as run_local_text_benchmarks
from scripts.run_local_browser_benchmarks import run as run_local_browser_benchmarks
from scripts.run_local_document_benchmarks import run as run_local_document_benchmarks
from scripts.run_local_vlm_benchmark_adapter import run as run_vlm_adapter_benchmark


DEFAULT_OUTPUT_DIR = DEFAULT_DATA_DIR / "benchmarks"


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_json(path: str | Path | None) -> dict[str, Any] | None:
    if not path:
        return None
    candidate = Path(path)
    if not candidate.exists():
        return None
    payload = json.loads(candidate.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else None


def _local_text_passed(summary: dict[str, Any]) -> bool:
    results = summary.get("results") or {}
    local_nlp = results.get("local_nlp") or {}
    local_rag = results.get("local_rag") or {}
    return bool(
        local_nlp.get("adapter_gate_passed")
        and local_rag.get("adapter_gate_passed")
        and local_nlp.get("benchmark_pass_rate") == 1.0
        and local_rag.get("benchmark_pass_rate") == 1.0
    )


def _stage_status(*, passed: bool, blocked: bool = False) -> str:
    if passed:
        return "passed"
    if blocked:
        return "blocked"
    return "failed"


def _layer_from_readiness(readiness: dict[str, Any] | None, layer_id: str) -> dict[str, Any]:
    if not readiness:
        return {
            "layer_id": layer_id,
            "ready_for_scoring": False,
            "source": "missing_readiness_artifact",
            "violations": ["readiness artifact was not produced"],
        }

    if readiness.get("layer_id") == layer_id:
        return {
            "layer_id": layer_id,
            "ready_for_scoring": bool(readiness.get("ready_for_scoring")),
            "source": "single_layer_readiness",
            "violations": list(readiness.get("violations") or []),
        }

    layer = (readiness.get("layers") or {}).get(layer_id)
    if isinstance(layer, dict):
        return {
            "layer_id": layer_id,
            "ready_for_scoring": bool(layer.get("ready_for_scoring")),
            "source": "default_layer_readiness",
            "violations": list(layer.get("violations") or []),
        }

    return {
        "layer_id": layer_id,
        "ready_for_scoring": False,
        "source": "missing_layer_result",
        "violations": [f"{layer_id} readiness result was not present"],
    }


def _blocked_layer(layer_id: str, reason: str) -> dict[str, Any]:
    return {
        "layer_id": layer_id,
        "ready_for_scoring": False,
        "source": "not_benchmarked_in_current_pipeline",
        "violations": [reason],
    }


def _combined_layer_readiness(
    *,
    local_text: dict[str, Any],
    local_accessibility: dict[str, Any],
    local_browser: dict[str, Any],
    local_document: dict[str, Any],
    vlm_adapter_summary: dict[str, Any],
) -> dict[str, Any]:
    local_text_readiness = _load_json((local_text.get("reports") or {}).get("default_layer_readiness"))
    accessibility_readiness = _load_json(
        (local_accessibility.get("reports") or {}).get("accessibility_readiness")
    )
    browser_readiness = _load_json((local_browser.get("reports") or {}).get("browser_readiness"))
    document_readiness = _load_json((local_document.get("reports") or {}).get("document_readiness"))
    vlm_readiness = _load_json((vlm_adapter_summary.get("reports") or {}).get("vlm_readiness"))

    layers = {
        "rag_mapping": _layer_from_readiness(local_text_readiness, "rag_mapping"),
        "nlp_judgement": _layer_from_readiness(local_text_readiness, "nlp_judgement"),
        "vlm_judgement": _layer_from_readiness(vlm_readiness, "vlm_judgement"),
        "browser_judgement": _layer_from_readiness(browser_readiness, "browser_judgement"),
        "accessibility_mapping": _layer_from_readiness(
            accessibility_readiness,
            "accessibility_mapping",
        ),
        "document_judgement": _layer_from_readiness(document_readiness, "document_judgement"),
    }
    ready_layer_ids = [
        layer_id
        for layer_id, layer in layers.items()
        if layer["ready_for_scoring"]
    ]
    blocked_layer_ids = [
        layer_id
        for layer_id, layer in layers.items()
        if not layer["ready_for_scoring"]
    ]
    return {
        "schema_version": "1.0",
        "ready_for_full_ai_scoring": not blocked_layer_ids,
        "layers": layers,
        "summary": {
            "layer_count": len(layers),
            "ready_layer_count": len(ready_layer_ids),
            "ready_layer_ids": ready_layer_ids,
            "blocked_layer_ids": blocked_layer_ids,
        },
        "note": (
            "This is a top-level engineering readiness view. A layer is marked ready "
            "only when its reviewed benchmark corpus and adapter benchmark gate pass. "
            "It does not claim that the whole GIGW audit engine is complete."
        ),
    }


def run(
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    *,
    vlm_adapter: AIAdapter | None = None,
    settings: AppSettings | None = None,
) -> dict[str, Any]:
    """Run all current local benchmark stages and write one consolidated report."""

    output_dir.mkdir(parents=True, exist_ok=True)
    local_text = run_local_text_benchmarks(output_dir)
    local_accessibility = run_local_accessibility_benchmarks(output_dir)
    local_browser = run_local_browser_benchmarks(output_dir)
    local_document = run_local_document_benchmarks(output_dir)
    vlm_corpus = build_vlm_benchmark(output_dir, settings=settings)
    vlm_adapter_summary = run_vlm_adapter_benchmark(
        Path(vlm_corpus["benchmark_file"]),
        output_dir,
        adapter=vlm_adapter,
        settings=settings,
    )

    local_text_passed = _local_text_passed(local_text)
    vlm_corpus_passed = bool(vlm_corpus.get("contract_valid"))
    vlm_packaging_passed = bool(
        vlm_adapter_summary.get("results", {}).get("visual_packaging_passed")
    )
    vlm_model_preflight_ready = bool(
        vlm_adapter_summary.get("results", {}).get("model_preflight_ready")
    )
    vlm_model_preflight_kind = str(
        vlm_adapter_summary.get("results", {}).get("model_preflight_kind") or ""
    )
    vlm_adapter_suite_passed = bool(
        vlm_adapter_summary.get("results", {}).get("suite_passed")
    )
    vlm_ready_for_scoring = bool(
        vlm_adapter_summary.get("results", {}).get("vlm_ready_for_scoring")
    )
    accessibility_passed = bool(
        local_accessibility.get("results", {}).get("suite", {}).get("adapter_gate_passed")
        and local_accessibility.get("results", {}).get("accessibility_ready_for_scoring")
    )
    browser_passed = bool(
        local_browser.get("results", {}).get("suite", {}).get("adapter_gate_passed")
        and local_browser.get("results", {}).get("browser_ready_for_scoring")
    )
    document_passed = bool(
        local_document.get("results", {}).get("suite", {}).get("adapter_gate_passed")
        and local_document.get("results", {}).get("document_ready_for_scoring")
    )

    structural_passed = bool(
        local_text_passed
        and accessibility_passed
        and browser_passed
        and document_passed
        and vlm_corpus_passed
        and vlm_packaging_passed
    )
    external_model_blocked = bool(
        not vlm_model_preflight_ready
        or not vlm_adapter_suite_passed
        or vlm_model_preflight_kind == "provided_test_adapter"
    )
    production_ready_for_ai_scoring = bool(
        structural_passed and vlm_ready_for_scoring and not external_model_blocked
    )
    combined_readiness = _combined_layer_readiness(
        local_text=local_text,
        local_accessibility=local_accessibility,
        local_browser=local_browser,
        local_document=local_document,
        vlm_adapter_summary=vlm_adapter_summary,
    )
    combined_readiness_path = output_dir / "model_layer_readiness_summary.json"
    _write_json(combined_readiness_path, combined_readiness)

    summary = {
        "schema_version": "1.0",
        "output_dir": str(output_dir),
        "production_ready_for_ai_scoring": production_ready_for_ai_scoring,
        "structural_benchmark_pipeline_passed": structural_passed,
        "external_model_blocked": external_model_blocked,
        "combined_layer_readiness": {
            "report": str(combined_readiness_path),
            "summary": combined_readiness["summary"],
        },
        "stages": {
            "local_text_nlp_rag": {
                "status": _stage_status(passed=local_text_passed),
                "case_count": local_text.get("case_count"),
                "summary_path": str(output_dir / "local_ai_benchmark_summary.json"),
                "results": local_text.get("results"),
            },
            "vlm_corpus": {
                "status": _stage_status(passed=vlm_corpus_passed),
                "case_count": vlm_corpus.get("case_count"),
                "benchmark_file": vlm_corpus.get("benchmark_file"),
                "asset_dir": vlm_corpus.get("asset_dir"),
            },
            "local_accessibility_mapping": {
                "status": _stage_status(passed=accessibility_passed),
                "case_count": local_accessibility.get("case_count"),
                "reports": local_accessibility.get("reports"),
                "results": local_accessibility.get("results"),
            },
            "local_browser_judgement": {
                "status": _stage_status(passed=browser_passed),
                "case_count": local_browser.get("case_count"),
                "browser_clause_count": local_browser.get("browser_clause_count"),
                "reports": local_browser.get("reports"),
                "results": local_browser.get("results"),
            },
            "local_document_judgement": {
                "status": _stage_status(passed=document_passed),
                "case_count": local_document.get("case_count"),
                "document_clause_count": local_document.get("document_clause_count"),
                "reports": local_document.get("reports"),
                "results": local_document.get("results"),
            },
            "vlm_adapter": {
                "status": _stage_status(
                    passed=vlm_adapter_suite_passed,
                    blocked=external_model_blocked,
                ),
                "adapter_id": vlm_adapter_summary.get("adapter_id"),
                "reports": vlm_adapter_summary.get("reports"),
                "results": vlm_adapter_summary.get("results"),
            },
        },
        "next_actions": [
            "Run this pipeline after every benchmark-corpus or adapter change.",
            "Configure an open-source VLM adapter before expecting VLM adapter benchmarks to pass.",
            "Run the expanded 11-clause VLM benchmark corpus against a real open-source VLM before release.",
            "After a real VLM passes, attach benchmark reports through settings before allowing AI findings into production scoring.",
        ],
        "integrity_note": (
            "This pipeline distinguishes local deterministic benchmark success from "
            "production AI scoring readiness. It must not be used to claim that an "
            "external LLM/VLM has been benchmarked unless the adapter stage passes "
            "with that configured model."
        ),
    }
    report_path = output_dir / "model_benchmark_pipeline_report.json"
    _write_json(report_path, summary)
    return summary


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the current GIGW AI model benchmark pipeline.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory where benchmark reports will be written.",
    )
    args = parser.parse_args(argv)
    summary = run(Path(args.output_dir))
    print(json.dumps(summary, indent=2))
    return 0 if summary["structural_benchmark_pipeline_passed"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(run_cli())
