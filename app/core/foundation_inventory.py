from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class FoundationComponent:
    component_id: str
    label: str
    path: str
    purpose: str
    required: bool = True

    def to_dict(self, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
        absolute_path = project_root / self.path
        exists = absolute_path.exists()
        kind = "directory" if absolute_path.is_dir() else "file" if absolute_path.is_file() else "missing"
        return {
            "component_id": self.component_id,
            "label": self.label,
            "path": self.path,
            "absolute_path": str(absolute_path),
            "purpose": self.purpose,
            "required": self.required,
            "exists": exists,
            "kind": kind,
        }


@dataclass(frozen=True)
class FoundationLayer:
    layer_id: str
    label: str
    purpose: str
    components: tuple[FoundationComponent, ...]

    def to_dict(self, project_root: Path = PROJECT_ROOT) -> dict[str, Any]:
        component_records = [
            component.to_dict(project_root)
            for component in self.components
        ]
        missing_required = [
            component["component_id"]
            for component in component_records
            if component["required"] and not component["exists"]
        ]
        return {
            "layer_id": self.layer_id,
            "label": self.label,
            "purpose": self.purpose,
            "components": component_records,
            "component_count": len(component_records),
            "missing_required_component_ids": missing_required,
            "valid": not missing_required,
        }


@dataclass(frozen=True)
class FoundationInventoryResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    layers: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "layers": self.layers,
            "summary": self.summary,
        }


FOUNDATION_LAYERS: tuple[FoundationLayer, ...] = (
    FoundationLayer(
        layer_id="knowledge",
        label="Official knowledge base",
        purpose="Owns exact GIGW clause data, automation metadata, provenance and validation.",
        components=(
            FoundationComponent("gigw_catalog", "GIGW clause catalog", "app/knowledge/gigw_clauses.json", "Canonical official clause catalog used by all findings."),
            FoundationComponent("automation_matrix", "Automation matrix", "app/knowledge/automation_matrix.json", "Clause-wise public testability, method, evidence-channel and confidence policy."),
            FoundationComponent("catalog_loader", "Clause loader", "app/knowledge/clauses_loader.py", "Typed loader for official clause records."),
            FoundationComponent("catalog_validator", "Catalog validator", "app/knowledge/catalog_validator.py", "Guards catalog structure and official clause counts."),
            FoundationComponent("matrix_validator", "Automation matrix validator", "app/knowledge/automation_matrix.py", "Guards method, evidence-channel and confidence metadata."),
        ),
    ),
    FoundationLayer(
        layer_id="input_pipeline",
        label="Input acquisition pipeline",
        purpose="Collects public-site evidence without making unsupported compliance judgements.",
        components=(
            FoundationComponent("settings", "Settings", "app/core/config.py", "Environment-backed runtime configuration."),
            FoundationComponent("audit_profile", "Audit profile", "app/core/audit_profile.py", "Single complete audit profile with crawl, render, document and security limits."),
            FoundationComponent("fetcher", "HTTP fetcher", "app/crawler/fetch_page.py", "HTTP retrieval and page metadata collection."),
            FoundationComponent("site_crawler", "Site crawler", "app/crawler/site_crawler.py", "Bounded multi-page crawler and crawl status accounting."),
            FoundationComponent("evidence_extractor", "HTML evidence extractor", "app/crawler/evidence_extractor.py", "Static HTML, link, image, form, metadata and text signals."),
            FoundationComponent("rendered_evidence", "Rendered evidence", "app/crawler/rendered_evidence.py", "Playwright rendered DOM, screenshots and browser-side signals."),
            FoundationComponent("document_inventory", "Document inventory", "app/crawler/document_inventory.py", "Public document-link discovery and metadata preparation."),
            FoundationComponent("document_fetcher", "Document fetcher", "app/documents/fetcher.py", "Safe document download and text/metadata extraction."),
            FoundationComponent("link_checker", "Link checker", "app/crawler/link_checker.py", "Broken-link and redirect evidence collection."),
            FoundationComponent("soft_404", "Soft-404 probe", "app/crawler/soft_404.py", "Controlled soft-404 behaviour evidence."),
            FoundationComponent("security_probe", "Passive security probe", "app/security/tls.py", "TLS and passive security evidence collection."),
        ),
    ),
    FoundationLayer(
        layer_id="evidence_storage",
        label="Evidence and artifact layer",
        purpose="Normalizes raw observations into traceable evidence IDs and persisted audit artifacts.",
        components=(
            FoundationComponent("evidence_graph", "Evidence graph", "app/evidence/graph.py", "Canonical evidence item and clause-evidence link graph."),
            FoundationComponent("evidence_completeness", "Evidence completeness", "app/evidence/completeness.py", "Clause-wise runtime evidence readiness assessment."),
            FoundationComponent("evidence_validator", "Evidence graph validator", "app/evidence/validator.py", "Integrity validation for evidence graph records."),
            FoundationComponent("vlm_manifest", "VLM screenshot manifest", "app/evidence/vlm_manifest.py", "Screenshot payload routing for visual model tasks."),
            FoundationComponent("artifact_store", "Artifact store", "app/storage/artifacts.py", "Run artifact persistence and hash/integrity metadata."),
            FoundationComponent("audit_store", "Audit store", "app/storage/audit_store.py", "SQLite audit run, event and artifact history."),
        ),
    ),
    FoundationLayer(
        layer_id="audit_engine",
        label="Audit execution engine",
        purpose="Controls which clause findings may execute, be accepted and enter scoring.",
        components=(
            FoundationComponent("engine_contracts", "Engine contracts", "app/engine/contracts.py", "Typed execution-plan and disposition contracts."),
            FoundationComponent("processing_engine", "Processing engine runner", "app/engine/processing_engine.py", "Single post-crawl engine path for evidence graph, execution plan, AI gating, ledger and scoring."),
            FoundationComponent("engine_coverage", "Engine coverage matrix", "app/engine/coverage.py", "Clause-level account joining executor mapping, AI tasks, findings, rejection reasons and score inclusion."),
            FoundationComponent("engine_planner", "Execution planner", "app/engine/planner.py", "Builds one grounded execution plan per official clause."),
            FoundationComponent("clause_executor", "Clause executor", "app/engine/executor.py", "Runs deterministic, browser and accessibility adapter layers."),
            FoundationComponent("executor_registry", "Executor registry", "app/engine/executor_registry.py", "Auditable inventory of executable clause adapters."),
            FoundationComponent("engine_gate", "Engine assessment gate", "app/engine/audit_engine.py", "Accepts/rejects findings by plan, evidence and confidence policy."),
            FoundationComponent("decision_validator", "Decision validator", "app/engine/decision_validator.py", "Detects unsupported decisions before reports/scoring."),
            FoundationComponent("engine_ledger", "Engine ledger", "app/engine/ledger.py", "Clause-level accountability ledger for dashboard and reports."),
            FoundationComponent("evidence_checks", "Acquired evidence checks", "app/scanners/evidence_checks.py", "Current public-evidence clause executors."),
            FoundationComponent("browser_checks", "Browser checks", "app/scanners/browser_checks.py", "Rendered/browser observation clause checks."),
            FoundationComponent("accessibility_engine_checks", "Accessibility engine checks", "app/scanners/accessibility_engine_checks.py", "axe-core/WCAG to GIGW finding bridge."),
        ),
    ),
    FoundationLayer(
        layer_id="ai_engine",
        label="AI processing layer",
        purpose="Separates RAG grounding, NLP judgement, VLM judgement, validation, benchmarking and scoring gates.",
        components=(
            FoundationComponent("ai_contracts", "AI contracts", "app/ai/contracts.py", "Task and adapter contracts for evidence-bound model execution."),
            FoundationComponent("ai_grounding", "RAG task planner", "app/ai/grounding.py", "Builds clause-grounded AI task packets from evidence IDs."),
            FoundationComponent("ai_task_readiness", "AI task readiness matrix", "app/ai/task_readiness.py", "Clause-wise readiness account for RAG, NLP, VLM and other AI task packets."),
            FoundationComponent("ai_retrieval", "Clause retrieval", "app/ai/retrieval.py", "Retrieval over official catalog context."),
            FoundationComponent("local_rag", "Local RAG adapter", "app/ai/local_rag.py", "Deterministic local retrieval-grounded processing path."),
            FoundationComponent("local_nlp", "Local NLP profiles", "app/ai/local_nlp.py", "Clause-specific deterministic NLP profile definitions."),
            FoundationComponent("visual_payload", "Visual payload builder", "app/ai/visual_payload.py", "Screenshot/VLM input payload preparation."),
            FoundationComponent("visual_rubrics", "Visual rubrics", "app/ai/visual_rubrics.py", "Clause-specific visual judgement rubrics."),
            FoundationComponent("ai_runner", "AI runner", "app/ai/runner.py", "Executes or safely skips AI tasks through configured adapters."),
            FoundationComponent("ai_response_schema", "AI response schema", "app/ai/response_schema.py", "Validates structured model responses."),
            FoundationComponent("ai_review", "AI review observations", "app/ai/review.py", "Preserves validated non-scoring AI observations with scoring-gate reasons."),
            FoundationComponent("ai_scoring_gate", "AI scoring gate", "app/ai/scoring_gate.py", "Prevents unbenchmarked model findings from entering scoring."),
            FoundationComponent("ai_benchmark_suite", "AI benchmark suite", "app/ai/benchmark_suite.py", "Benchmark packaging for adapter readiness."),
            FoundationComponent("vlm_deployment_gate", "VLM deployment gate", "scripts/prepare_vlm_deployment.py", "Preflight, benchmark and production-readiness gate for visual model scoring."),
        ),
    ),
    FoundationLayer(
        layer_id="interfaces",
        label="Interfaces, reports and validation",
        purpose="Exposes audit execution and explains results without becoming the source of truth.",
        components=(
            FoundationComponent("complete_audit", "Complete audit facade", "app/pipeline/complete_audit.py", "Single public entrypoint for a complete audit run."),
            FoundationComponent("orchestrator", "Audit orchestrator", "app/pipeline/orchestrator.py", "End-to-end crawl, render, scan, AI, report and artifact flow."),
            FoundationComponent("job_manager", "Job manager", "app/pipeline/job_manager.py", "Background audit execution, progress and cancellation control."),
            FoundationComponent("json_report", "JSON report", "app/reports/json_report.py", "Full and compact machine-readable audit report."),
            FoundationComponent("html_report", "HTML report", "app/reports/html_report.py", "Human-readable audit report."),
            FoundationComponent("dashboard", "Streamlit dashboard", "app/ui/dashboard.py", "Interactive audit UI and audit history view."),
            FoundationComponent("health_check", "Health check script", "scripts/health_check.py", "Runtime dependency and foundation validation entrypoint."),
            FoundationComponent("foundation_validator", "Foundation validator script", "scripts/validate_foundation.py", "Project foundation acceptance entrypoint."),
        ),
    ),
)


HYGIENE_WARNING_PATHS = {
    "app/knowledge copy": "Duplicate/scratch knowledge directory; canonical knowledge files live in app/knowledge.",
    "venv": "Legacy virtual environment detected; canonical project commands currently use .venv.",
}


def build_foundation_inventory(
    project_root: str | Path | None = None,
) -> FoundationInventoryResult:
    root = Path(project_root) if project_root else PROJECT_ROOT
    errors: list[str] = []
    warnings: list[str] = []
    layer_records = [layer.to_dict(root) for layer in FOUNDATION_LAYERS]

    for layer in layer_records:
        for component_id in layer["missing_required_component_ids"]:
            errors.append(f"{layer['layer_id']}: missing required component {component_id}.")

    for relative_path, note in HYGIENE_WARNING_PATHS.items():
        if (root / relative_path).exists():
            warnings.append(f"workspace_hygiene: {relative_path}: {note}")

    component_count = sum(layer["component_count"] for layer in layer_records)
    missing_required_count = sum(
        len(layer["missing_required_component_ids"])
        for layer in layer_records
    )
    return FoundationInventoryResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        layers=layer_records,
        summary={
            "layer_count": len(layer_records),
            "component_count": component_count,
            "missing_required_component_count": missing_required_count,
            "warning_count": len(warnings),
            "canonical_note": (
                "This inventory defines the canonical foundation modules. Scratch folders and "
                "legacy environments are reported as hygiene warnings, not used as source of truth."
            ),
        },
    )
