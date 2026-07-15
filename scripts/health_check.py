from __future__ import annotations

import importlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.knowledge.automation_matrix import validate_automation_matrix_file
from app.knowledge.catalog_validator import validate_catalog_file
from app.knowledge.evidence_capability import assess_evidence_capability
from app.accessibility.external_engine import DEFAULT_AXE_SOURCE_PATH
from app.ai.factory import build_ai_adapter_from_settings
from app.ai.benchmark_readiness import load_configured_ai_layer_readiness
from app.ai.deployment import build_ai_model_deployment_status
from app.ai.local_nlp import validate_local_nlp_profiles
from app.ai.model_preflight import preflight_ai_model
from app.ai.scoring_gate import gate_ai_findings_for_scoring, validate_ai_scoring_gate
from app.core.audit_profile import DEFAULT_AUDIT_PROFILE_ID, get_audit_profile
from app.core.config import get_settings
from app.core.foundation_inventory import build_foundation_inventory
from app.evidence.graph import build_evidence_graph
from app.evidence.validator import validate_evidence_graph
from app.pipeline.audit_validation import validate_audit_findings
from app.pipeline.foundation_acceptance import validate_foundation
from app.storage.audit_store import AuditStore
from app.engine.executor_registry import validate_clause_executor_registry
from app.scanners.evidence_checks import validate_evidence_check_registry


REQUIRED_MODULES = {
    "beautifulsoup4": "bs4",
    "fastapi": "fastapi",
    "httpx": "httpx",
    "pandas": "pandas",
    "pillow": "PIL",
    "pydantic": "pydantic",
    "pytest": "pytest",
    "python-multipart": "multipart",
    "requests": "requests",
    "streamlit": "streamlit",
    "uvicorn": "uvicorn",
}
OPTIONAL_MODULES = {
    "openpyxl": "openpyxl",
    "playwright": "playwright",
    "pypdf": "pypdf",
    "python-docx": "docx",
}


def _module_status(module_name: str) -> dict:
    try:
        module = importlib.import_module(module_name)
    except Exception as error:  # noqa: BLE001 - health check reports import failures.
        return {"available": False, "error": str(error)}
    version = getattr(module, "__version__", None)
    return {"available": True, "version": version}


def _command_version(command: str) -> dict:
    command_path = shutil.which(command)
    if not command_path:
        return {"available": False, "error": f"{command} was not found on PATH."}
    try:
        completed = subprocess.run(
            [command_path, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except Exception as error:  # noqa: BLE001 - health check reports command failures.
        return {"available": False, "path": command_path, "error": str(error)}
    return {
        "available": completed.returncode == 0,
        "path": command_path,
        "version": completed.stdout.strip() or completed.stderr.strip(),
        "error": completed.stderr.strip() if completed.returncode != 0 else None,
    }


def _axe_core_status() -> dict:
    return {
        "available": DEFAULT_AXE_SOURCE_PATH.is_file(),
        "path": str(DEFAULT_AXE_SOURCE_PATH),
        "note": (
            "Required for real axe-core accessibility engine execution. "
            "If unavailable, audits still run and record external accessibility as unavailable."
        ),
    }


def _playwright_browser_status() -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as error:  # noqa: BLE001 - health check reports import failures.
        return {"available": False, "error": str(error), "browsers": {}}

    browsers: dict[str, dict] = {}
    try:
        with sync_playwright() as playwright:
            for engine in ("chromium", "firefox", "webkit"):
                path = Path(getattr(playwright, engine).executable_path)
                try:
                    installed = path.is_file()
                    error = None
                except OSError as error_value:
                    installed = None
                    error = str(error_value)
                browsers[engine] = {
                    "installed": installed,
                    "executable_path": str(path),
                    "error": error,
                }
    except Exception as error:  # noqa: BLE001 - health check reports runtime failures.
        return {"available": False, "error": str(error), "browsers": browsers}

    installed_count = sum(1 for browser in browsers.values() if browser["installed"] is True)
    unknown_count = sum(1 for browser in browsers.values() if browser["installed"] is None)
    explicitly_missing_count = sum(1 for browser in browsers.values() if browser["installed"] is False)
    return {
        "available": installed_count > 0 if installed_count or not unknown_count else None,
        "complete_matrix_available": (
            installed_count == len(browsers)
            if not unknown_count
            else None
        ),
        "installed_count": installed_count,
        "explicitly_missing_count": explicitly_missing_count,
        "unknown_count": unknown_count,
        "required_count": len(browsers),
        "browsers": browsers,
        "note": (
            "Missing browser binaries do not stop an audit. Their capture attempts are retained as unavailable "
            "Q13 evidence and do not count as completed cross-browser coverage."
        ),
    }


def _latest_vlm_deployment_gate_status(settings) -> dict:
    report_path = settings.data_dir / "benchmarks" / "vlm_deployment_gate_report.json"
    if not report_path.is_file():
        return {
            "available": False,
            "report_path": str(report_path),
            "status": "not_run",
            "ready_for_production_scoring": False,
            "note": "Run scripts/prepare_vlm_deployment.py to create the VLM deployment-gate report.",
        }
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        return {
            "available": False,
            "report_path": str(report_path),
            "status": "unreadable",
            "ready_for_production_scoring": False,
            "error": str(error),
        }
    return {
        "available": True,
        "report_path": str(report_path),
        "status": payload.get("status"),
        "ready_for_production_scoring": bool(payload.get("ready_for_production_scoring")),
        "configured_adapter": payload.get("configured_adapter"),
        "configured_model": payload.get("configured_model"),
        "adapter_id": payload.get("adapter_id"),
        "blocked_reasons": list(payload.get("blocked_reasons") or [])[:20],
        "integrity_note": payload.get("integrity_note"),
    }


def main() -> int:
    required_modules = {
        package_name: _module_status(module_name)
        for package_name, module_name in REQUIRED_MODULES.items()
    }
    optional_modules = {
        package_name: _module_status(module_name)
        for package_name, module_name in OPTIONAL_MODULES.items()
    }
    optional_tools = {
        "node": _command_version("node"),
        "npm_cmd": _command_version("npm.cmd"),
        "axe_core_javascript": _axe_core_status(),
        "playwright_browsers": _playwright_browser_status(),
    }

    catalog_result = validate_catalog_file()
    matrix_result = validate_automation_matrix_file()
    capability_result = assess_evidence_capability()
    foundation_inventory = build_foundation_inventory()
    default_profile = get_audit_profile(DEFAULT_AUDIT_PROFILE_ID)
    settings = get_settings()
    ai_model_preflight = preflight_ai_model(settings).to_dict()
    ai_model_deployment = build_ai_model_deployment_status(
        benchmark_readiness=load_configured_ai_layer_readiness(settings),
        preflight_status=ai_model_preflight,
        settings=settings,
    )
    vlm_deployment_gate = _latest_vlm_deployment_gate_status(settings)
    ai_adapter = build_ai_adapter_from_settings(settings)
    sample_findings = [
        {
            "clause_id": "Q05",
            "domain": "quality",
            "title": "Sample finding",
            "status": "pass",
            "severity": "major",
            "evidence": "Sample evidence.",
            "fix": "Sample fix.",
            "automation_level": "automated",
            "method": "rule",
            "confidence": 0.9,
            "reference": "GIGW 3.0 Quality Guideline 5",
            "evidence_locations": [
                {
                    "page_url": "https://example.gov.in/",
                    "signal": "title",
                }
            ],
        }
    ]
    audit_validation_result = validate_audit_findings(sample_findings)
    sample_graph = build_evidence_graph(
        {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "discovered_url_count": 1,
            "frontier_url_count": 0,
            "limits_reached": [],
            "page_status_counts": {"completed": 1},
            "robots": {"status": "not_checked"},
            "sitemap_urls": [],
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {"title": "Example"},
                }
            ],
        },
        sample_findings,
        audit_url="https://example.gov.in/",
    )
    graph_result = validate_evidence_graph(sample_graph)
    evidence_check_registry = validate_evidence_check_registry()
    clause_executor_registry = validate_clause_executor_registry()
    local_nlp_profiles = validate_local_nlp_profiles()
    sample_ai_execution = {
        "accepted_findings": [
            {
                "clause_id": "Q09",
                "status": "partial",
                "metadata": {
                    "ai_task_id": "health-ai-task",
                    "ai_roles": ["rag_mapping", "nlp_judgement"],
                },
            }
        ]
    }
    sample_ai_layer_readiness = {
        "layers": {
            "rag_mapping": {"ready_for_scoring": False},
            "nlp_judgement": {"ready_for_scoring": False},
            "vlm_judgement": {"ready_for_scoring": False},
        }
    }
    sample_ai_scoring_gate = gate_ai_findings_for_scoring(
        sample_ai_execution,
        sample_ai_layer_readiness,
    )
    ai_scoring_gate_validation = validate_ai_scoring_gate(
        sample_ai_execution,
        sample_ai_layer_readiness,
        sample_ai_scoring_gate,
    )
    foundation_acceptance = validate_foundation()

    storage_ok = True
    storage_error = None
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
            store = AuditStore(Path(temp_dir) / "health.sqlite3")
            audit_id = store.create_run("https://example.gov.in/", "readiness")
            store.record_event(audit_id, "health_check", "Storage health check event.")
            store.finish_run(audit_id, status="completed")
            storage_ok = store.get_run(audit_id) is not None
    except Exception as error:  # noqa: BLE001 - health check reports storage failures.
        storage_ok = False
        storage_error = str(error)

    required_imports_ok = all(status["available"] for status in required_modules.values())
    valid = (
        required_imports_ok
        and catalog_result.valid
        and matrix_result.valid
        and capability_result.valid
        and foundation_inventory.valid
        and audit_validation_result.valid
        and graph_result.valid
        and evidence_check_registry["valid"]
        and clause_executor_registry.valid
        and local_nlp_profiles.valid
        and ai_scoring_gate_validation.valid
        and foundation_acceptance.valid
        and storage_ok
    )

    payload = {
        "valid": valid,
        "python": sys.executable,
        "project_root": str(ROOT),
        "settings": settings.to_dict(),
        "ai_runtime": {
            "adapter_id": getattr(ai_adapter, "adapter_id", ai_adapter.__class__.__name__),
            "configured_adapter": settings.ai_adapter,
            "model_name": getattr(ai_adapter, "model_name", settings.ai_model_name),
            "endpoint_configured": bool(settings.ai_endpoint_url),
            "preflight_ready_to_benchmark": ai_model_preflight.get("ready_to_benchmark"),
            "deployment_ready_for_scoring": ai_model_deployment.get("ready_for_scoring"),
            "runtime_note": (
                "No-model mode is fail-closed and abstains. Configure "
                "GIGW_AUDITOR_AI_ADAPTER=local_rag for deterministic catalog-grounded "
                "local text processing, local_accessibility/local_browser/local_document "
                "for deterministic evidence-mapping layer checks, ollama_json for an Ollama-compatible open-source "
                "local text model, ollama_vision_json for an Ollama-compatible "
                "open-source local VLM using rendered screenshots, layered_local for "
                "separate local RAG/NLP/browser/accessibility/document routing plus "
                "VLM routing, or http_json for a custom evidence-bound model service."
            ),
        },
        "ai_model_preflight": ai_model_preflight,
        "ai_model_deployment": ai_model_deployment,
        "vlm_deployment_gate": vlm_deployment_gate,
        "required_modules": required_modules,
        "optional_modules": optional_modules,
        "optional_tools": optional_tools,
        "catalog": catalog_result.to_dict(),
        "automation_matrix": matrix_result.to_dict(),
        "foundation_inventory": foundation_inventory.to_dict(),
        "default_audit_profile": default_profile.to_dict(),
        "evidence_capability": capability_result.to_dict()["summary"],
        "audit_validation": audit_validation_result.to_dict(),
        "evidence_graph": graph_result.to_dict(),
        "evidence_check_registry": evidence_check_registry,
        "clause_executor_registry": clause_executor_registry.to_dict(),
        "local_nlp_profiles": local_nlp_profiles.to_dict(),
        "ai_scoring_gate_validation": ai_scoring_gate_validation.to_dict(),
        "foundation_acceptance": foundation_acceptance.to_dict(),
        "storage": {
            "valid": storage_ok,
            "error": storage_error,
        },
        "notes": [
            "The complete audit uses Playwright for rendered evidence; if unavailable, the pipeline records that gap instead of inventing browser evidence.",
            "The complete browser matrix targets Chromium, Firefox and WebKit; missing binaries remain explicit Q13 evidence gaps.",
            "pypdf, python-docx and openpyxl enable deeper document text/metadata extraction.",
            "Run Streamlit from the .venv interpreter shown in the python field.",
        ],
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0 if valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
