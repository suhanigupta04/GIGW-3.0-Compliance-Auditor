from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.ai.benchmark_readiness import load_configured_ai_layer_readiness
from app.ai.factory import build_ai_adapter_from_settings
from app.ai.grounding import build_ai_audit_tasks
from app.ai.local_nlp import validate_local_nlp_profiles
from app.core.audit_profile import get_audit_profile
from app.core.config import get_settings
from app.core.enums import AuditMode
from app.core.foundation_inventory import build_foundation_inventory
from app.engine.audit_engine import build_engine_assessment
from app.engine.executor_registry import validate_clause_executor_registry
from app.engine.decision_validator import validate_findings_against_execution_plan
from app.engine.planner import build_audit_execution_plan
from app.engine.processing_engine import run_processing_engine
from app.engine.validator import validate_execution_plan
from app.evidence.completeness import assess_evidence_completeness
from app.evidence.graph import build_evidence_graph
from app.evidence.validator import validate_evidence_graph
from app.knowledge.automation_matrix import validate_automation_matrix_file
from app.knowledge.catalog_validator import validate_catalog_file
from app.knowledge.evidence_capability import assess_evidence_capability
from app.scanners.evidence_checks import validate_evidence_check_registry


@dataclass(frozen=True)
class FoundationAcceptanceResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "checks": self.checks,
        }


def _representative_graph() -> dict[str, Any]:
    primary_crawl = {
        "requested_url": "https://example.gov.in/",
        "status": "completed",
        "stop_reason": "queue_exhausted",
        "discovered_url_count": 1,
        "frontier_url_count": 0,
        "limits_reached": [],
        "page_status_counts": {"completed": 1},
        "robots": {"status": "loaded"},
        "sitemap_urls": [],
        "pages": [
            {
                "requested_url": "https://example.gov.in/",
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "signals": {
                    "title": "Example Portal",
                    "language": "en",
                    "language_links": [{"href": "/hi", "hreflang": "hi"}],
                },
            }
        ],
    }
    return build_evidence_graph(
        primary_crawl,
        [],
        rendered_pages=[
            {
                "requested_url": "https://example.gov.in/hi",
                "final_url": "https://example.gov.in/hi",
                "status": "completed",
                "diagnostics": {"renderer": "playwright.chromium"},
                "regional_text_evidence": [
                    {
                        "scripts": ["Devanagari"],
                        "text": "भारत सरकार",
                        "computed_font_family": "Noto Sans Devanagari",
                    }
                ],
            }
        ],
        browser_evidence={
            "status": "collected",
            "observations": [
                {
                    "observation_id": "BE-FOUNDATION-001",
                    "category": "regional_text_rendering",
                    "page_url": "https://example.gov.in/hi",
                    "status": "evidence_collected",
                    "summary": "Representative regional text evidence.",
                    "related_gigw_clauses": ["Q13", "L10"],
                    "confidence": 0.9,
                    "signals": {},
                    "limitation": "Representative foundation acceptance evidence only.",
                }
            ],
        },
        language_target_crawl={
            "status": "completed",
            "pages": [
                {
                    "requested_url": "https://example.gov.in/hi",
                    "final_url": "https://example.gov.in/hi",
                    "status": "completed",
                    "signals": {"title": "उदाहरण", "language": "hi"},
                }
            ],
        },
        rendered_route_crawl={
            "status": "completed",
            "pages": [
                {
                    "requested_url": "https://example.gov.in/services",
                    "final_url": "https://example.gov.in/services",
                    "status": "completed",
                    "signals": {"title": "Services", "language": "en"},
                }
            ],
        },
        multilingual_pair_manifest={
            "status": "collected",
            "pairs": [
                {
                    "pair_id": "MLP-foundation",
                    "source_url": "https://example.gov.in/",
                    "target_url": "https://example.gov.in/hi",
                    "status": "completed_pair",
                    "relation_confidence": 0.99,
                }
            ],
        },
        audit_url="https://example.gov.in/",
    )


def _representative_audit_result() -> dict[str, Any]:
    return {
        "url": "https://example.gov.in/",
        "audit_mode": "readiness",
        "crawl": {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "discovered_url_count": 1,
            "frontier_url_count": 0,
            "limits_reached": [],
            "page_status_counts": {"completed": 1},
            "robots": {"status": "loaded"},
            "sitemap_urls": [],
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {
                        "title": "Example Portal",
                        "language": "en",
                        "last_updated_text": "Last updated: 1 July 2026",
                        "images_total": 1,
                        "images_missing_alt": 0,
                        "headings": [{"level": 1, "text": "Example Portal"}],
                        "links": [
                            {"href": "https://example.gov.in/about", "text": "About us"},
                            {"href": "https://example.gov.in/contact", "text": "Contact us"},
                            {"href": "https://example.gov.in/help", "text": "Help"},
                        ],
                        "visible_text_sample": (
                            "About us Contact us Help services schemes social media "
                            "last updated information."
                        ),
                    },
                }
            ],
        },
        "rendered_pages": [
            {
                "requested_url": "https://example.gov.in/",
                "final_url": "https://example.gov.in/",
                "status": "completed",
                "title": "Example Portal",
                "text_sample": (
                    "About us Contact us Help services schemes social media "
                    "last updated information."
                ),
                "dom_summary": {"document_language": "en"},
                "headings": [{"level": 1, "text": "Example Portal"}],
                "links": [{"href": "https://example.gov.in/contact", "text": "Contact us"}],
            }
        ],
    }


def validate_foundation() -> FoundationAcceptanceResult:
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict[str, Any] = {}

    catalog = validate_catalog_file()
    matrix = validate_automation_matrix_file()
    capability = assess_evidence_capability()
    inventory = build_foundation_inventory()
    registry = validate_evidence_check_registry()
    executor_registry = validate_clause_executor_registry()
    local_nlp_profiles = validate_local_nlp_profiles()
    checks["catalog"] = catalog.to_dict()
    checks["automation_matrix"] = matrix.to_dict()
    checks["evidence_capability"] = capability.to_dict()["summary"]
    checks["foundation_inventory"] = inventory.to_dict()
    checks["evidence_check_registry"] = registry
    checks["clause_executor_registry"] = executor_registry.to_dict()
    checks["local_nlp_profiles"] = local_nlp_profiles.to_dict()
    if not catalog.valid:
        errors.extend(f"catalog: {error}" for error in catalog.errors)
    if not matrix.valid:
        errors.extend(f"automation_matrix: {error}" for error in matrix.errors)
    if not capability.valid:
        errors.extend(f"evidence_capability: {error}" for error in capability.errors)
    if not inventory.valid:
        errors.extend(f"foundation_inventory: {error}" for error in inventory.errors)
    if not registry["valid"]:
        errors.extend(f"evidence_check_registry: {error}" for error in registry["errors"])
    if not executor_registry.valid:
        errors.extend(f"clause_executor_registry: {error}" for error in executor_registry.errors)
    if not local_nlp_profiles.valid:
        errors.extend(f"local_nlp_profiles: {error}" for error in local_nlp_profiles.errors)
    warnings.extend(f"catalog: {warning}" for warning in catalog.warnings)
    warnings.extend(f"automation_matrix: {warning}" for warning in matrix.warnings)
    warnings.extend(f"foundation_inventory: {warning}" for warning in inventory.warnings)
    warnings.extend(f"evidence_check_registry: {warning}" for warning in registry["warnings"])
    warnings.extend(f"clause_executor_registry: {warning}" for warning in executor_registry.warnings)
    warnings.extend(f"local_nlp_profiles: {warning}" for warning in local_nlp_profiles.warnings)

    profile = get_audit_profile()
    profile.crawl_config(AuditMode.READINESS)
    profile.render_config(AuditMode.READINESS)
    profile.document_fetch_config(AuditMode.READINESS)
    profile.security_config(AuditMode.READINESS)
    checks["default_audit_profile"] = profile.to_dict()
    if set(profile.render_browser_engines) != {"chromium", "firefox", "webkit"}:
        errors.append("default_audit_profile: complete browser-engine matrix is not configured.")

    graph = _representative_graph()
    graph_validation = validate_evidence_graph(graph)
    checks["representative_evidence_graph"] = graph_validation.to_dict()
    if not graph_validation.valid:
        errors.extend(f"representative_evidence_graph: {error}" for error in graph_validation.errors)
    required_evidence_types = {
        "browser_observation",
        "multilingual_page_pair",
        "regional_text_rendering",
    }
    observed_evidence_types = set((graph.get("summary") or {}).get("evidence_type_counts") or {})
    missing_types = sorted(required_evidence_types - observed_evidence_types)
    if missing_types:
        errors.append(
            "representative_evidence_graph: missing required foundation evidence types: "
            + ", ".join(missing_types)
        )

    completeness = assess_evidence_completeness(
        {
            "crawl": {"pages": [{"status": "completed"}]},
            "language_target_crawl": {"pages": [{"status": "completed"}]},
            "rendered_route_crawl": {"pages": [{"status": "completed"}]},
            "rendered_pages": [{"status": "completed", "text_sample": "Example"}],
        },
        graph,
    )
    checks["representative_evidence_completeness"] = completeness.to_dict()["summary"]
    public_crawl = completeness.channel_status["public_crawl"]
    if public_crawl["evidence_count"] != 3:
        errors.append(
            "representative_evidence_completeness: supplemental acquisition is not included "
            f"in public_crawl evidence count (observed {public_crawl['evidence_count']}, expected 3)."
        )

    execution_plan = build_audit_execution_plan(
        {
            "crawl": {"pages": [{"status": "completed"}]},
            "language_target_crawl": {"pages": [{"status": "completed"}]},
            "rendered_route_crawl": {"pages": [{"status": "completed"}]},
            "rendered_pages": [{"status": "completed", "text_sample": "Example"}],
        },
        graph,
    ).to_dict()
    execution_plan_validation = validate_execution_plan(execution_plan, graph)
    checks["representative_execution_plan"] = execution_plan_validation.to_dict()
    checks["representative_execution_plan_summary"] = execution_plan["summary"]
    if not execution_plan_validation.valid:
        errors.extend(
            f"representative_execution_plan: {error}"
            for error in execution_plan_validation.errors
        )
    ai_task_plan = build_ai_audit_tasks(
        {
            "crawl": {"pages": [{"status": "completed"}]},
            "language_target_crawl": {"pages": [{"status": "completed"}]},
            "rendered_route_crawl": {"pages": [{"status": "completed"}]},
            "rendered_pages": [{"status": "completed", "text_sample": "Example"}],
        },
        execution_plan,
        graph,
    ).to_dict()
    checks["representative_ai_task_plan"] = {
        "task_count": ai_task_plan["task_count"],
        "ready_task_count": ai_task_plan["ready_task_count"],
        "blocked_task_count": ai_task_plan["blocked_task_count"],
        "summary": ai_task_plan["summary"],
    }
    if ai_task_plan["task_count"] <= 0:
        errors.append("representative_ai_task_plan: no AI task contracts were generated.")

    settings = get_settings()
    benchmark_readiness = load_configured_ai_layer_readiness(settings)
    processing_outputs = run_processing_engine(
        _representative_audit_result(),
        ai_adapter=build_ai_adapter_from_settings(settings),
        benchmark_readiness=benchmark_readiness,
    )
    checks["representative_processing_engine"] = {
        "final_finding_count": len(processing_outputs.get("findings") or []),
        "accepted_finding_count": processing_outputs["engine_assessment"]["summary"][
            "accepted_finding_count"
        ],
        "scored_checks": processing_outputs["score"]["scored_checks"],
        "final_gigw_score_publishable": processing_outputs["score"][
            "final_gigw_score_publishable"
        ],
    }
    checks["representative_ai_task_plan"] = {
        "task_count": processing_outputs["ai_task_plan"]["task_count"],
        "ready_task_count": processing_outputs["ai_task_plan"]["ready_task_count"],
        "blocked_task_count": processing_outputs["ai_task_plan"]["blocked_task_count"],
        "summary": processing_outputs["ai_task_plan"]["summary"],
    }
    checks["representative_ai_execution"] = processing_outputs["ai_execution"]["summary"]
    checks["representative_ai_scoring_gate"] = processing_outputs["ai_scoring_gate"][
        "summary"
    ]
    checks["representative_ai_model_deployment"] = processing_outputs[
        "ai_model_deployment"
    ]["summary"]
    if processing_outputs["ai_task_plan"]["ready_task_count"] <= 0:
        errors.append("representative_ai_task_plan: configured engine produced no ready AI tasks.")
    if processing_outputs["ai_execution"]["summary"]["accepted_finding_count"] <= 0:
        errors.append(
            "representative_ai_execution: configured local engine produced no accepted AI findings."
        )
    if processing_outputs["ai_scoring_gate"]["scoring_accepted_ai_finding_count"] <= 0:
        errors.append(
            "representative_ai_scoring_gate: benchmark-ready local findings were not accepted by the scoring gate."
        )
    if processing_outputs["score"]["final_gigw_score_publishable"]:
        errors.append(
            "representative_processing_engine: representative run incorrectly published a full GIGW score."
        )

    decision_validation = validate_findings_against_execution_plan(
        processing_outputs["findings"],
        processing_outputs["execution_plan"],
    )
    checks["representative_engine_decision_validation"] = decision_validation.to_dict()
    if not decision_validation.valid:
        errors.extend(
            f"representative_engine_decision_validation: {error}"
            for error in decision_validation.errors
        )
    engine_assessment = build_engine_assessment(
        processing_outputs["findings"],
        processing_outputs["execution_plan"],
    )
    checks["representative_engine_assessment"] = engine_assessment["summary"]
    if not engine_assessment["valid"]:
        errors.append("representative_engine_assessment: grounded assessment is invalid.")

    return FoundationAcceptanceResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        checks=checks,
    )
