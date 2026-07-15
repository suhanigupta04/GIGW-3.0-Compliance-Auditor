from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any
from urllib.parse import unquote, urldefrag, urljoin, urlsplit


DOCUMENT_TYPE_BY_EXTENSION = {
    "pdf": "pdf",
    "doc": "word",
    "docx": "word",
    "xls": "spreadsheet",
    "xlsx": "spreadsheet",
    "ppt": "presentation",
    "pptx": "presentation",
    "zip": "archive",
    "csv": "spreadsheet",
    "rtf": "text",
    "txt": "text",
}
DOCUMENT_DELIVERY_PATH_KEYWORDS = (
    "/sites/default/files/",
    "/upload",
    "/uploads",
    "/writereaddata",
    "/download",
    "/downloads",
    "/file",
    "/files",
    "/media",
)
DOCUMENT_TEXT_KEYWORDS = (
    "pdf",
    "doc",
    "docx",
    "xls",
    "xlsx",
    "ppt",
    "pptx",
    "csv",
    "rtf",
    "zip",
    "download",
    "document",
    "form",
    "report",
    "notice",
    "circular",
    "order",
    "tender",
    "notification",
    "manual",
    "guideline",
)
SPECIFIC_DOCUMENT_TEXT_KEYWORDS = tuple(
    keyword
    for keyword in DOCUMENT_TEXT_KEYWORDS
    if keyword not in {"download", "document"}
)


def _clean_text(value: Any) -> str:
    return " ".join(str(value or "").split())


def _document_id(url: str) -> str:
    return f"doc_{sha256(url.encode('utf-8')).hexdigest()[:16]}"


def _extension(url: str) -> str:
    parsed = urlsplit(url)
    haystack = unquote(f"{parsed.path} {parsed.query}").lower()
    path_tail = haystack.rsplit("/", 1)[-1]
    if "." not in path_tail:
        return ""
    candidate = path_tail.rsplit(".", 1)[-1].split("&", 1)[0].split("=", 1)[0]
    return candidate if candidate in DOCUMENT_TYPE_BY_EXTENSION else ""


def _link_haystack(link: dict[str, Any], normalized_url: str) -> str:
    return " ".join(
        _clean_text(value).lower()
        for value in (
            normalized_url,
            link.get("href"),
            link.get("text"),
            link.get("title"),
            link.get("aria_label"),
            link.get("context"),
            link.get("format_hint"),
        )
    )


def infer_document_extension(link: dict[str, Any], normalized_url: str) -> str:
    extension = _extension(normalized_url)
    if extension:
        return extension
    haystack = _link_haystack(link, normalized_url)
    for candidate in DOCUMENT_TYPE_BY_EXTENSION:
        if candidate in haystack.split() or f".{candidate}" in haystack or f"({candidate})" in haystack:
            return candidate
    return ""


def is_document_link(link: dict[str, Any], normalized_url: str) -> bool:
    if infer_document_extension(link, normalized_url):
        return True
    parsed = urlsplit(normalized_url)
    path = unquote(parsed.path or "").lower()
    haystack = _link_haystack(link, normalized_url)
    return any(keyword in path for keyword in DOCUMENT_DELIVERY_PATH_KEYWORDS) and any(
        keyword in haystack for keyword in SPECIFIC_DOCUMENT_TEXT_KEYWORDS
    )


def normalize_document_url(href: str | None, base_url: str) -> str | None:
    raw_href = (href or "").strip()
    if not raw_href:
        return None
    if raw_href.lower().startswith(("mailto:", "tel:", "javascript:", "data:", "#")):
        return None
    absolute_url = urljoin(base_url, raw_href)
    absolute_url, _fragment = urldefrag(absolute_url)
    parsed = urlsplit(absolute_url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return absolute_url


@dataclass(frozen=True)
class DocumentRecord:
    document_id: str
    url: str
    source_page_url: str
    raw_href: str | None
    extension: str
    document_type: str
    link_text: str
    title: str | None = None
    aria_label: str | None = None
    target: str | None = None
    rel: list[str] = field(default_factory=list)
    context: str | None = None
    size_text: str | None = None
    format_hint: str | None = None
    usage_instruction_present: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "url": self.url,
            "source_page_url": self.source_page_url,
            "raw_href": self.raw_href,
            "extension": self.extension,
            "document_type": self.document_type,
            "link_text": self.link_text,
            "title": self.title,
            "aria_label": self.aria_label,
            "target": self.target,
            "rel": self.rel,
            "context": self.context,
            "size_text": self.size_text,
            "format_hint": self.format_hint,
            "usage_instruction_present": self.usage_instruction_present,
        }


def build_document_record(
    source_page_url: str,
    file_link: dict[str, Any],
    normalized_url: str,
) -> DocumentRecord:
    extension = infer_document_extension(file_link, normalized_url)
    document_type = DOCUMENT_TYPE_BY_EXTENSION.get(extension, "unknown")
    return DocumentRecord(
        document_id=_document_id(normalized_url),
        url=normalized_url,
        source_page_url=source_page_url,
        raw_href=file_link.get("href"),
        extension=extension,
        document_type=document_type,
        link_text=_clean_text(file_link.get("text")),
        title=file_link.get("title"),
        aria_label=file_link.get("aria_label"),
        target=file_link.get("target"),
        rel=list(file_link.get("rel") or []),
        context=_clean_text(file_link.get("context")),
        size_text=file_link.get("size_text"),
        format_hint=file_link.get("format_hint") or extension.upper(),
        usage_instruction_present=bool(file_link.get("usage_instruction_present")),
    )


def build_document_records_from_links(
    source_page_url: str,
    links: list[dict[str, Any]],
) -> list[DocumentRecord]:
    records: list[DocumentRecord] = []
    for link in links:
        normalized_url = normalize_document_url(link.get("href"), source_page_url)
        if not normalized_url or not is_document_link(link, normalized_url):
            continue
        records.append(build_document_record(source_page_url, link, normalized_url))
    return records


def build_rendered_document_inventory(rendered_pages: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = []
    for page in rendered_pages or []:
        if page.get("status") != "completed":
            continue
        source_page_url = page.get("final_url") or page.get("requested_url")
        if not source_page_url:
            continue
        documents.extend(
            {
                **record.to_dict(),
                "source_layer": "rendered_dom",
            }
            for record in build_document_records_from_links(str(source_page_url), list(page.get("links") or []))
        )
    return documents


def merge_document_inventories(*inventories: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for inventory in inventories:
        for document in inventory or []:
            key = (
                str(document.get("document_id") or document.get("url") or ""),
                str(document.get("source_page_url") or ""),
            )
            if not key[0] or key in seen:
                continue
            merged.append(document)
            seen.add(key)
    return merged


def group_duplicate_documents(documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for document in documents:
        document_id = str(document.get("document_id") or "")
        if not document_id:
            continue
        grouped.setdefault(document_id, []).append(document)
    return [
        {
            "document_id": document_id,
            "url": records[0].get("url"),
            "count": len(records),
            "source_pages": sorted(
                {
                    str(record.get("source_page_url"))
                    for record in records
                    if record.get("source_page_url")
                }
            ),
        }
        for document_id, records in sorted(grouped.items())
        if len(records) > 1
    ]
