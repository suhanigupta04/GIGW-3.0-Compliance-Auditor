from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog
from app.knowledge.evidence_capability import assess_evidence_capability


CHANNEL_TO_ENGINEERING_LAYER = {
    "visual_model_output": "VLM judgement over rendered screenshots",
    "screenshot": "Rendered screenshot capture and screenshot manifest",
    "rendered_dom": "Multi-page Playwright rendered DOM evidence",
    "rendered_text": "Rendered/static text extraction and NLP judgement",
    "browser_interaction": "Safe scripted browser interactions",
    "accessibility_tree": "Accessibility tree and axe/Pa11y-style checks",
    "tool_result": "External accessibility/security tool adapters",
    "rag_clause_context": "Production evidence-grounded retrieval and judgement",
    "backend_evidence": "Optional backend/evaluator evidence workflow",
    "backend_document_evidence": "Optional backend document upload/review workflow",
    "ocr_text": "OCR fallback for scanned/image-based text evidence",
    "public_security_probe": "Passive public security evidence",
    "tls_metadata": "TLS certificate/protocol evidence",
    "public_document_inventory": "Public document inventory",
    "public_crawl": "Multi-page public crawler",
    "http_headers": "HTTP header capture",
}


@dataclass(frozen=True)
class ClauseGap:
    clause_id: str
    domain: str | None
    title: str | None
    implementation_status: str
    primary_method: str
    public_testability: str
    confidence_ceiling: float
    current_evidence_support: str
    missing_or_partial_channels: list[str] = field(default_factory=list)
    next_engineering_layers: list[str] = field(default_factory=list)
    backend_optional: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "clause_id": self.clause_id,
            "domain": self.domain,
            "title": self.title,
            "implementation_status": self.implementation_status,
            "primary_method": self.primary_method,
            "public_testability": self.public_testability,
            "confidence_ceiling": self.confidence_ceiling,
            "current_evidence_support": self.current_evidence_support,
            "missing_or_partial_channels": self.missing_or_partial_channels,
            "next_engineering_layers": self.next_engineering_layers,
            "backend_optional": self.backend_optional,
        }


def build_guideline_gap_analysis(matrix: dict[str, Any] | None = None) -> dict[str, Any]:
    """Map every catalog clause to current system support and required layers."""

    matrix = matrix or load_automation_matrix()
    catalog = get_clause_catalog()
    capability = assess_evidence_capability(matrix)
    capability_by_clause = {
        str(entry.get("clause_id")): entry
        for entry in capability.entries
    }
    matrix_by_clause = {
        str(entry.get("clause_id")): entry
        for entry in matrix.get("entries", [])
        if isinstance(entry, dict)
    }

    clause_gaps: list[dict[str, Any]] = []
    for clause in catalog.all():
        matrix_entry = matrix_by_clause.get(clause.clause_id, {})
        capability_entry = capability_by_clause.get(clause.clause_id, {})
        channel_details = capability_entry.get("evidence_channels") or []
        missing_or_partial_channels = [
            str(channel.get("channel"))
            for channel in channel_details
            if channel.get("status") in {"missing", "partial", "planned"}
        ]
        next_layers = sorted(
            {
                CHANNEL_TO_ENGINEERING_LAYER.get(channel, channel)
                for channel in missing_or_partial_channels
            }
        )
        backend_optional = any(
            channel in {"backend_evidence", "backend_document_evidence"}
            for channel in missing_or_partial_channels
        )
        clause_gaps.append(
            ClauseGap(
                clause_id=clause.clause_id,
                domain=clause.domain.value,
                title=clause.title,
                implementation_status=str(matrix_entry.get("implementation_status") or "unknown"),
                primary_method=str(matrix_entry.get("primary_method") or "unknown"),
                public_testability=str(matrix_entry.get("public_testability") or "unknown"),
                confidence_ceiling=float(matrix_entry.get("confidence_ceiling") or 0.0),
                current_evidence_support=str(capability_entry.get("current_evidence_support") or "unknown"),
                missing_or_partial_channels=missing_or_partial_channels,
                next_engineering_layers=next_layers,
                backend_optional=backend_optional,
            ).to_dict()
        )

    method_counts = Counter(gap["primary_method"] for gap in clause_gaps)
    implementation_counts = Counter(gap["implementation_status"] for gap in clause_gaps)
    support_counts = Counter(gap["current_evidence_support"] for gap in clause_gaps)
    layer_counts = Counter(
        layer
        for gap in clause_gaps
        for layer in gap["next_engineering_layers"]
    )
    return {
        "schema_version": "1.0",
        "clause_count": len(clause_gaps),
        "clauses": clause_gaps,
        "summary": {
            "implementation_counts": dict(implementation_counts),
            "method_counts": dict(method_counts),
            "current_evidence_support_counts": dict(support_counts),
            "next_engineering_layer_counts": dict(layer_counts),
            "backend_optional_clause_count": sum(1 for gap in clause_gaps if gap["backend_optional"]),
            "roadmap_note": (
                "This maps the official catalog to the current system foundation. "
                "Backend evidence is optional for public audits; missing backend proof "
                "reduces confidence for affected clauses instead of blocking the run."
            ),
        },
    }
