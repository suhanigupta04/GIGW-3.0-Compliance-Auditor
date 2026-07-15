from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any


PLAN_SCHEMA_VERSION = "1.0"
MAX_DOCUMENTS_IN_PLAN = 500

PLANNED_METHOD_BY_EXTENSION = {
    "pdf": "pdf_text_metadata_extraction",
    "docx": "docx_text_metadata_extraction",
    "xlsx": "spreadsheet_metadata_extraction",
    "xls": "legacy_spreadsheet_converter_required",
    "pptx": "presentation_metadata_extraction",
    "ppt": "legacy_presentation_converter_required",
    "doc": "legacy_word_converter_required",
    "csv": "csv_metadata_extraction",
    "rtf": "rich_text_extraction",
    "txt": "plain_text_extraction",
    "zip": "archive_manifest_extraction",
}


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def _planned_method(extension: str, document_type: str) -> str:
    if extension in PLANNED_METHOD_BY_EXTENSION:
        return PLANNED_METHOD_BY_EXTENSION[extension]
    if document_type == "unknown":
        return "unknown_document_type_review"
    return f"{document_type}_document_extraction"


@dataclass(frozen=True)
class DocumentEvidencePlanItem:
    document_id: str
    url: str
    source_page_url: str
    extension: str
    document_type: str
    link_text: str
    planned_method: str
    status: str = "inventory_only"
    content_extracted: bool = False
    requires_fetch: bool = True
    evidence_note: str = (
        "Document was discovered during crawl inventory. Its content has not "
        "yet been fetched or parsed by the auditor."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "url": self.url,
            "source_page_url": self.source_page_url,
            "extension": self.extension,
            "document_type": self.document_type,
            "link_text": self.link_text,
            "planned_method": self.planned_method,
            "status": self.status,
            "content_extracted": self.content_extracted,
            "requires_fetch": self.requires_fetch,
            "evidence_note": self.evidence_note,
        }


def build_document_evidence_plan(
    site_signals: dict[str, Any] | None,
    max_documents: int = MAX_DOCUMENTS_IN_PLAN,
) -> dict[str, Any]:
    """Create a truthful audit plan for discovered downloadable documents.

    The crawler inventory proves that document links exist. This layer does not
    fetch or parse those files. It records exactly what the backend document
    extraction layer must process later.
    """

    documents = list((site_signals or {}).get("document_inventory") or [])
    limited_documents = documents[:max_documents]
    plan_items: list[dict[str, Any]] = []

    for document in limited_documents:
        extension = _clean(document.get("extension")).lower()
        document_type = _clean(document.get("document_type")) or "unknown"
        url = _clean(document.get("url"))
        if not url:
            continue
        plan_items.append(
            DocumentEvidencePlanItem(
                document_id=_clean(document.get("document_id")) or url,
                url=url,
                source_page_url=_clean(document.get("source_page_url")),
                extension=extension,
                document_type=document_type,
                link_text=_clean(document.get("link_text")),
                planned_method=_planned_method(extension, document_type),
            ).to_dict()
        )

    type_counts = Counter(item["document_type"] for item in plan_items)
    extension_counts = Counter(item["extension"] or "unknown" for item in plan_items)
    method_counts = Counter(item["planned_method"] for item in plan_items)

    return {
        "schema_version": PLAN_SCHEMA_VERSION,
        "status": "not_applicable" if not plan_items else "inventory_only",
        "documents": plan_items,
        "summary": {
            "document_count": len(plan_items),
            "total_discovered_documents": len(documents),
            "truncated": len(documents) > len(plan_items),
            "content_extracted_count": 0,
            "requires_fetch_count": len(plan_items),
            "document_type_counts": dict(type_counts),
            "extension_counts": dict(extension_counts),
            "planned_method_counts": dict(method_counts),
            "evidence_note": (
                "Document links are part of the audit input scope. Current "
                "status is inventory only; document contents are not yet "
                "included in compliance findings."
            ),
        },
    }
