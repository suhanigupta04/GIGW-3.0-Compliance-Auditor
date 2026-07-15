from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix


CHANNEL_CAPABILITIES = {
    "public_crawl": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "crawler",
        "notes": "HTTPX/BeautifulSoup multi-page crawl with page-level signals.",
    },
    "http_headers": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "crawler",
        "notes": "Response headers are captured per crawled page.",
    },
    "rendered_dom": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "browser",
        "notes": "Multi-page Playwright rendered DOM evidence exists with GIGW-aware target selection.",
    },
    "rendered_text": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "static_html/browser",
        "notes": "Static and rendered visible text samples are collected; NLP judgement remains a later layer.",
    },
    "screenshot": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "browser",
        "notes": "Desktop and responsive rendered screenshots are collected and written into a VLM input manifest.",
    },
    "accessibility_tree": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "browser",
        "notes": "Browser accessibility snapshots are collected from rendered pages; external axe/Pa11y remains separate.",
    },
    "tool_result": {
        "status": "implemented",
        "stage": "analysis_adapter",
        "layer": "accessibility/security",
        "notes": (
            "Rendered accessibility prechecks and local axe-core execution/normalization are integrated. "
            "Tool results remain evidence inputs and do not establish whole-clause compliance by themselves."
        ),
    },
    "rag_clause_context": {
        "status": "implemented",
        "stage": "processing",
        "layer": "ai/retrieval",
        "notes": (
            "AI task packets include deterministic retrieval-grounded official GIGW "
            "catalog context, catalog hashes, and clause references. This is local "
            "RAG grounding, not a free-form model judgement."
        ),
    },
    "browser_interaction": {
        "status": "partial",
        "stage": "acquisition",
        "layer": "browser",
        "notes": (
            "Safe keyboard traversal, allowlisted control activation and clause-targeted browser observations "
            "are collected; deeper clause-specific scripted interactions are pending."
        ),
    },
    "public_security_probe": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "security",
        "notes": "Passive TLS, certificate and security header evidence is collected without invasive scanning.",
    },
    "public_document_inventory": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "documents",
        "notes": "Public downloadable document links are inventoried from static and rendered crawl evidence.",
    },
    "passive_link_status": {
        "status": "implemented",
        "stage": "analysis_adapter",
        "layer": "link_checker",
        "notes": (
            "Bounded passive HEAD/GET link status checking includes validated redirects, temporary-failure "
            "retry, source-page mapping and explicit incomplete-scope accounting."
        ),
    },
    "tls_metadata": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "security",
        "notes": "Passive TLS certificate/protocol metadata extraction is implemented.",
    },
    "visual_model_output": {
        "status": "missing",
        "stage": "future_model_layer",
        "layer": "ai/vlm",
        "notes": "Screenshots are collected, but no production vision model is configured.",
    },
    "backend_evidence": {
        "status": "missing",
        "stage": "optional_backend",
        "layer": "backend_audit",
        "notes": "Backend evidence upload/review workflow is not implemented yet.",
    },
    "backend_document_evidence": {
        "status": "missing",
        "stage": "optional_backend",
        "layer": "backend_audit/documents",
        "notes": "Evaluator or department-supplied backend documents/certificates are not supported yet.",
    },
    "ocr_text": {
        "status": "missing",
        "stage": "conditional_acquisition",
        "layer": "documents/ocr",
        "notes": "OCR is not implemented. Ordinary PDF/document text extraction is tracked separately and must not be called OCR.",
    },
    "document_text": {
        "status": "implemented",
        "stage": "acquisition",
        "layer": "documents",
        "notes": "Bounded machine-readable text extraction exists for supported public document formats.",
    },
}

STATUS_RANK = {
    "implemented": 3,
    "partial": 2,
    "planned": 1,
    "missing": 0,
}


@dataclass(frozen=True)
class EvidenceCapabilityAssessment:
    valid: bool
    errors: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    entries: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "summary": self.summary,
            "entries": self.entries,
        }


def _entry_support_status(channel_statuses: list[str]) -> str:
    if not channel_statuses:
        return "not_declared"
    if all(status == "implemented" for status in channel_statuses):
        return "implemented"
    if all(status in {"implemented", "partial"} for status in channel_statuses):
        return "partial"
    if any(status in {"implemented", "partial"} for status in channel_statuses):
        return "partial_with_gaps"
    return "missing"


def assess_evidence_capability(matrix: dict[str, Any] | None = None) -> EvidenceCapabilityAssessment:
    matrix = matrix or load_automation_matrix()
    entries: list[dict[str, Any]] = []
    errors: list[str] = []

    for entry in matrix.get("entries", []):
        channels = list(entry.get("evidence_channels") or [])
        channel_details = []
        for channel in channels:
            capability = CHANNEL_CAPABILITIES.get(channel)
            if not capability:
                errors.append(f"Unknown evidence channel '{channel}' for {entry.get('clause_id')}.")
                capability = {
                    "status": "missing",
                    "stage": "unknown",
                    "layer": "unknown",
                    "notes": "No capability definition exists for this channel.",
                }
            channel_details.append(
                {
                    "channel": channel,
                    **capability,
                }
            )
        channel_statuses = [detail["status"] for detail in channel_details]
        entries.append(
            {
                "clause_id": entry.get("clause_id"),
                "implementation_status": entry.get("implementation_status"),
                "primary_method": entry.get("primary_method"),
                "current_evidence_support": _entry_support_status(channel_statuses),
                "evidence_channels": channel_details,
                "lowest_channel_status": min(
                    channel_statuses,
                    key=lambda status: STATUS_RANK.get(status, -1),
                    default="not_declared",
                ),
            }
        )

    support_counts = Counter(item["current_evidence_support"] for item in entries)
    channel_counts = Counter(
        detail["status"]
        for item in entries
        for detail in item["evidence_channels"]
    )
    stage_channel_counts: dict[str, Counter] = {}
    for item in entries:
        for detail in item["evidence_channels"]:
            stage = str(detail.get("stage") or "unknown")
            stage_channel_counts.setdefault(stage, Counter())[str(detail["status"])] += 1
    return EvidenceCapabilityAssessment(
        valid=not errors,
        errors=errors,
        entries=entries,
        summary={
            "clause_count": len(entries),
            "support_counts": dict(support_counts),
            "channel_status_counts": dict(channel_counts),
            "stage_channel_status_counts": {
                stage: dict(counts)
                for stage, counts in sorted(stage_channel_counts.items())
            },
        "capability_note": (
            "This assesses current evidence infrastructure, not final clause compliance. "
            "Missing channels identify required foundation layers before production model analysis."
        ),
        "acquisition_boundary_note": (
            "Core public-site acquisition is separate from clause-specific browser workflows, "
            "conditional OCR, optional backend proof and future model outputs."
        ),
        },
    )
