from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.knowledge.clauses_loader import get_clause_catalog
from app.knowledge.automation_matrix import load_automation_matrix


CHANNEL_NOTES = {
    "public_crawl": "Completed HTTP crawl pages are available.",
    "http_headers": "HTTP response headers are available.",
    "rendered_dom": "Browser-rendered DOM evidence is available.",
    "rendered_text": "Rendered or static page text evidence is available.",
    "screenshot": "Rendered screenshots are available for visual/VLM checks.",
    "accessibility_tree": "Browser accessibility snapshot evidence is available.",
    "tool_result": "Tool/precheck results are available.",
    "rag_clause_context": "Retrieval-grounded official clause context is attached to AI task packets.",
    "browser_interaction": "Browser automation evidence is available, but scripted interactions may still be clause-specific.",
    "public_security_probe": "Passive public security evidence is available.",
    "passive_link_status": "Passive link-check status evidence is available.",
    "tls_metadata": "TLS certificate/protocol metadata was not collected.",
    "public_document_inventory": "Public downloadable document links are inventoried from the crawled website.",
    "visual_model_output": "VLM judgement output was not collected.",
    "backend_evidence": "Backend/admin evidence was not supplied.",
    "backend_document_evidence": "Backend/evaluator-supplied document evidence was not supplied.",
    "ocr_text": "Machine-readable document text evidence is available when extracted; scanned-image OCR may still be missing.",
    "document_text": "Machine-readable text was extracted from a public document without implying OCR.",
}

JUDGEMENT_ALLOWED_IMPLEMENTATION_STATUSES = {"implemented", "partially_implemented"}
JUDGEMENT_OUTPUT_CHANNELS = {"visual_model_output"}


@dataclass(frozen=True)
class EvidenceCompletenessAssessment:
    valid: bool
    summary: dict[str, Any] = field(default_factory=dict)
    channel_status: dict[str, dict[str, Any]] = field(default_factory=dict)
    clauses: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "summary": self.summary,
            "channel_status": self.channel_status,
            "clauses": self.clauses,
        }


def _rendered_pages(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    pages = audit_result.get("rendered_pages")
    if isinstance(pages, list):
        return [page for page in pages if isinstance(page, dict)]
    primary = audit_result.get("rendered_evidence")
    return [primary] if isinstance(primary, dict) else []


def _accessibility_analyses(audit_result: dict[str, Any]) -> list[dict[str, Any]]:
    external = audit_result.get("external_accessibility_analyses")
    if isinstance(external, list):
        return [analysis for analysis in external if isinstance(analysis, dict)]
    analyses = audit_result.get("accessibility_analyses")
    if isinstance(analyses, list):
        return [analysis for analysis in analyses if isinstance(analysis, dict)]
    primary = audit_result.get("accessibility_analysis")
    return [primary] if isinstance(primary, dict) else []


def _collected_channels(audit_result: dict[str, Any], evidence_graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    crawl = audit_result.get("crawl") or {}
    crawl_pages = [
        page
        for crawl_scope in (
            crawl,
            audit_result.get("language_target_crawl") or {},
            audit_result.get("rendered_route_crawl") or {},
        )
        for page in crawl_scope.get("pages") or []
        if isinstance(page, dict)
    ]
    completed_crawl_pages = [page for page in crawl_pages if page.get("status") == "completed"]
    rendered_pages = _rendered_pages(audit_result)
    completed_rendered_pages = [page for page in rendered_pages if page.get("status") == "completed"]
    accessibility_analyses = _accessibility_analyses(audit_result)
    graph_summary = evidence_graph.get("summary") or {}
    evidence_type_counts = graph_summary.get("evidence_type_counts") or {}
    artifact_manifest = audit_result.get("artifact_manifest") or {}
    security_evidence = audit_result.get("security_evidence") or {}
    link_check = audit_result.get("link_check") or {}
    document_fetch = audit_result.get("document_fetch") or {}
    document_evidence_plan = audit_result.get("document_evidence_plan") or {}
    ocr_readiness = audit_result.get("ocr_readiness") or {}
    site_signals = audit_result.get("site_signals") or {}
    ai_task_plan = audit_result.get("ai_task_plan") or {}
    ai_execution = audit_result.get("ai_execution") or {}
    tls = security_evidence.get("tls") or {}
    artifact_screenshots = artifact_manifest.get("screenshots") or []
    fetched_documents = [
        document
        for document in (document_fetch.get("documents") or [])
        if isinstance(document, dict)
    ]
    extracted_documents = [
        document
        for document in fetched_documents
        if document.get("content_extracted") or document.get("text_artifact_path")
    ]
    ocr_documents = [
        document
        for document in fetched_documents
        if ((document.get("extraction_metadata") or {}).get("text_layer") or {}).get("ocr_performed")
    ]

    rendered_text_count = sum(1 for page in rendered_pages if page.get("text_sample"))
    static_text_count = evidence_type_counts.get("html_signal", 0)
    screenshot_count = sum(1 for page in rendered_pages if page.get("screenshot_path")) or len(artifact_screenshots)
    responsive_screenshot_count = sum(
        1
        for page in rendered_pages
        for snapshot in page.get("responsive_snapshots") or []
        if snapshot.get("screenshot_path")
    )
    accessibility_snapshot_count = sum(1 for page in rendered_pages if page.get("accessibility_snapshot"))
    accessibility_check_count = sum(
        len(analysis.get("checks") or [])
        for analysis in accessibility_analyses
    )
    accessibility_rule_count = sum(
        len(analysis.get("rules") or [])
        for analysis in accessibility_analyses
    )
    external_accessibility_rule_count = int(evidence_type_counts.get("external_accessibility_rule", 0))
    public_document_count = (
        int((document_evidence_plan.get("summary") or {}).get("document_count") or 0)
        or len(site_signals.get("document_inventory") or [])
        or int(evidence_type_counts.get("document_link", 0))
    )
    retrieval_grounded_task_count = int(
        (ai_task_plan.get("summary") or {}).get("retrieval_grounded_task_count")
        or sum(
            1
            for task in ai_task_plan.get("tasks") or []
            if isinstance(task, dict)
            and (
                ((task.get("processing_layers") or {}).get("retrieval_grounding") or {}).get("enabled")
                or ((task.get("retrieval_context") or {}).get("primary_clause") or {}).get("clause_id")
            )
        )
    )
    visual_model_output_count = sum(
        1
        for finding in ai_execution.get("accepted_findings") or []
        if isinstance(finding, dict)
        and (
            finding.get("method") == "vlm"
            or ((finding.get("metadata") or {}).get("ai_roles") and "vlm_judgement" in (finding.get("metadata") or {}).get("ai_roles"))
        )
    )
    link_check_summary = link_check.get("summary") or {}
    passive_link_status_count = (
        len(link_check.get("links") or [])
        or int(link_check_summary.get("checked_count") or 0)
        or int(link_check_summary.get("checked_link_count") or 0)
        or int(evidence_type_counts.get("link_status", 0))
    )

    channel_values = {
        "public_crawl": {
            "collected": bool(completed_crawl_pages),
            "evidence_count": len(completed_crawl_pages),
        },
        "http_headers": {
            "collected": bool(evidence_type_counts.get("http_header")),
            "evidence_count": int(evidence_type_counts.get("http_header", 0)),
        },
        "rendered_dom": {
            "collected": bool(completed_rendered_pages),
            "evidence_count": len(completed_rendered_pages),
        },
        "rendered_text": {
            "collected": bool(rendered_text_count or static_text_count),
            "evidence_count": rendered_text_count or int(static_text_count),
        },
        "screenshot": {
            "collected": bool(screenshot_count or responsive_screenshot_count),
            "evidence_count": screenshot_count + responsive_screenshot_count,
        },
        "accessibility_tree": {
            "collected": bool(accessibility_snapshot_count or evidence_type_counts.get("accessibility_snapshot")),
            "evidence_count": accessibility_snapshot_count or int(evidence_type_counts.get("accessibility_snapshot", 0)),
        },
        "tool_result": {
            "collected": bool(
                accessibility_check_count
                or accessibility_rule_count
                or evidence_type_counts.get("accessibility_check")
                or external_accessibility_rule_count
            ),
            "evidence_count": (
                max(
                    accessibility_check_count + accessibility_rule_count,
                    int(evidence_type_counts.get("accessibility_check", 0)),
                )
                + external_accessibility_rule_count
            ),
        },
        "rag_clause_context": {
            "collected": bool(retrieval_grounded_task_count),
            "evidence_count": retrieval_grounded_task_count,
        },
        "browser_interaction": {
            "collected": any((page.get("interaction_trace") or {}).get("status") == "completed" for page in rendered_pages),
            "evidence_count": sum(
                1
                for page in rendered_pages
                if (page.get("interaction_trace") or {}).get("status") == "completed"
            ),
        },
        "public_security_probe": {
            "collected": bool(evidence_type_counts.get("http_header") or audit_result.get("url", "").startswith("https://")),
            "evidence_count": int(evidence_type_counts.get("http_header", 0)),
        },
        "passive_link_status": {
            "collected": link_check.get("status") == "completed" or bool(passive_link_status_count),
            "evidence_count": passive_link_status_count,
        },
        "tls_metadata": {
            "collected": tls.get("status") == "completed" or bool(evidence_type_counts.get("tls_metadata")),
            "evidence_count": int(evidence_type_counts.get("tls_metadata", 0)) or (1 if tls.get("status") == "completed" else 0),
        },
        "visual_model_output": {
            "collected": bool(visual_model_output_count),
            "evidence_count": visual_model_output_count,
        },
        "backend_evidence": {
            "collected": False,
            "evidence_count": 0,
        },
        "backend_document_evidence": {
            "collected": False,
            "evidence_count": 0,
        },
        "public_document_inventory": {
            "collected": bool(public_document_count),
            "evidence_count": public_document_count,
        },
        "ocr_text": {
            "collected": bool(ocr_documents),
            "evidence_count": len(ocr_documents),
            "ready_for_collection": bool(ocr_readiness.get("ready_for_ocr")),
            "readiness_status": (
                "ready"
                if ocr_readiness.get("ready_for_ocr")
                else "blocked"
                if ocr_readiness
                else "unknown"
            ),
            "readiness_errors": list(ocr_readiness.get("errors") or []),
        },
        "document_text": {
            "collected": bool(extracted_documents or evidence_type_counts.get("document_text_sample")),
            "evidence_count": len(extracted_documents) or int(evidence_type_counts.get("document_text_sample", 0)),
        },
    }

    return {
        channel: {
            **value,
            "note": CHANNEL_NOTES.get(channel, "No channel note defined."),
        }
        for channel, value in channel_values.items()
    }


def _judgement_eligibility(
    implementation_status: str,
    runtime_evidence_status: str,
    missing_channels: list[str],
) -> dict[str, Any]:
    if runtime_evidence_status in {"missing", "not_declared"}:
        return {
            "judgement_allowed": False,
            "judgement_status": "not_judgeable_missing_evidence",
            "judgement_reason": "Required evidence channels were not collected for this run.",
        }
    if implementation_status not in JUDGEMENT_ALLOWED_IMPLEMENTATION_STATUSES:
        return {
            "judgement_allowed": False,
            "judgement_status": "not_judgeable_checker_not_implemented",
            "judgement_reason": (
                "Evidence channels may exist, but the clause-specific checker or AI judgement "
                "layer is not implemented yet."
            ),
        }
    if runtime_evidence_status == "partial" or missing_channels:
        return {
            "judgement_allowed": True,
            "judgement_status": "limited_judgement_only",
            "judgement_reason": (
                "A current checker exists, but evidence is incomplete. Any result must remain "
                "low/limited confidence."
            ),
        }
    return {
        "judgement_allowed": True,
        "judgement_status": "judgeable",
        "judgement_reason": "Required channels are collected and a checker exists for this clause.",
    }


def assess_evidence_completeness(
    audit_result: dict[str, Any],
    evidence_graph: dict[str, Any],
    matrix: dict[str, Any] | None = None,
) -> EvidenceCompletenessAssessment:
    matrix = matrix or load_automation_matrix()
    catalog = get_clause_catalog()
    channel_status = _collected_channels(audit_result, evidence_graph)
    clauses: list[dict[str, Any]] = []

    for entry in matrix.get("entries", []):
        clause_id = str(entry.get("clause_id") or "")
        catalog_clause = catalog.get(clause_id)
        channels = [str(channel) for channel in entry.get("evidence_channels") or []]
        collected = [channel for channel in channels if channel_status.get(channel, {}).get("collected")]
        missing = [channel for channel in channels if channel not in collected]
        input_channels = [channel for channel in channels if channel not in JUDGEMENT_OUTPUT_CHANNELS]
        collected_input_channels = [channel for channel in input_channels if channel in collected]
        missing_input_channels = [channel for channel in input_channels if channel not in collected_input_channels]
        required_count = len(channels)
        completeness = (len(collected) / required_count) if required_count else 0.0
        if required_count == 0:
            status = "not_declared"
        elif not collected:
            status = "missing"
        elif not missing:
            status = "complete"
        else:
            status = "partial"
        implementation_status = str(entry.get("implementation_status") or "unknown")
        input_status = (
            "not_declared"
            if not input_channels
            else "missing"
            if not collected_input_channels
            else "complete"
            if not missing_input_channels
            else "partial"
        )
        judgement = _judgement_eligibility(
            implementation_status,
            input_status,
            missing_input_channels,
        )
        clauses.append(
            {
                "clause_id": clause_id,
                "domain": catalog_clause.domain.value if catalog_clause else None,
                "title": catalog_clause.title if catalog_clause else None,
                "primary_method": entry.get("primary_method"),
                "implementation_status": implementation_status,
                "required_channels": channels,
                "collected_channels": collected,
                "missing_channels": missing,
                "judgement_input_channels": input_channels,
                "collected_judgement_input_channels": collected_input_channels,
                "missing_judgement_input_channels": missing_input_channels,
                "runtime_judgement_input_status": input_status,
                "runtime_evidence_status": status,
                "runtime_evidence_completeness": round(completeness, 3),
                "confidence_ceiling": entry.get("confidence_ceiling"),
                **judgement,
            }
        )

    status_counts = Counter(clause["runtime_evidence_status"] for clause in clauses)
    method_counts = Counter(
        clause["primary_method"]
        for clause in clauses
        if clause["runtime_evidence_status"] in {"complete", "partial"}
    )
    channel_counts = Counter(
        "collected" if detail.get("collected") else "missing"
        for detail in channel_status.values()
    )
    judgement_counts = Counter(clause["judgement_status"] for clause in clauses)
    average_completeness = (
        sum(float(clause["runtime_evidence_completeness"]) for clause in clauses) / len(clauses)
        if clauses
        else 0.0
    )
    return EvidenceCompletenessAssessment(
        valid=True,
        channel_status=channel_status,
        clauses=clauses,
        summary={
            "clause_count": len(clauses),
            "average_runtime_evidence_completeness": round(average_completeness * 100, 2),
            "runtime_status_counts": dict(status_counts),
            "judgement_status_counts": dict(judgement_counts),
            "judgeable_clause_count": sum(1 for clause in clauses if clause["judgement_allowed"]),
            "not_judgeable_clause_count": sum(1 for clause in clauses if not clause["judgement_allowed"]),
            "supported_method_counts": dict(method_counts),
            "channel_collection_counts": dict(channel_counts),
            "collected_channels": sorted(
                channel for channel, detail in channel_status.items() if detail.get("collected")
            ),
            "missing_channels": sorted(
                channel for channel, detail in channel_status.items() if not detail.get("collected")
            ),
            "completeness_note": (
                "Runtime evidence completeness measures broad evidence-channel collection. "
                "Judgement eligibility separately controls whether a clause can be responsibly "
                "evaluated by the current checker/AI layers."
            ),
        },
    )
