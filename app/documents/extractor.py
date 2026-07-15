from __future__ import annotations

import importlib
import io
from dataclasses import dataclass, field
from typing import Any


TEXT_EXTENSIONS = {"txt", "csv", "rtf", "xml", "json", "md"}
PDF_EXTENSIONS = {"pdf"}
DOCX_EXTENSIONS = {"docx"}
XLSX_EXTENSIONS = {"xlsx"}
MAX_PDF_PAGES_INSPECTED = 250


@dataclass(frozen=True)
class DocumentExtractionResult:
    status: str
    method: str | None = None
    text: str | None = None
    text_sample: str | None = None
    text_length: int = 0
    page_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def content_extracted(self) -> bool:
        return self.status == "extracted" and bool(self.text_sample)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "method": self.method,
            "text_sample": self.text_sample,
            "text_length": self.text_length,
            "page_count": self.page_count,
            "metadata": self.metadata,
            "error": self.error,
            "content_extracted": self.content_extracted,
        }


def _clean_text(text: str, max_chars: int) -> str:
    return " ".join(text.split())[:max_chars]


def _sample(text: str | None, sample_chars: int) -> str | None:
    if not text:
        return None
    return text[:sample_chars]


def _extract_text_bytes(content: bytes, max_chars: int, sample_chars: int) -> DocumentExtractionResult:
    try:
        raw_text = content.decode("utf-8")
        method = "utf8_text_extraction"
        encoding = "utf-8"
    except UnicodeDecodeError:
        raw_text = content.decode("latin-1", errors="replace")
        method = "latin1_text_extraction"
        encoding = "latin-1"
    text = _clean_text(raw_text, max_chars)
    return DocumentExtractionResult(
        status="extracted" if text else "empty",
        method=method,
        text=text or None,
        text_sample=_sample(text, sample_chars),
        text_length=len(text),
        metadata={
            "encoding": encoding,
            "text_layer": {"text_source": "decoded_text_bytes", "ocr_performed": False},
        },
    )


def _optional_module(module_name: str):
    try:
        return importlib.import_module(module_name)
    except Exception as error:  # noqa: BLE001 - reported as extraction unavailability.
        return error


def _extract_pdf(content: bytes, max_chars: int, sample_chars: int) -> DocumentExtractionResult:
    module_or_error = _optional_module("pypdf")
    if isinstance(module_or_error, Exception):
        return DocumentExtractionResult(
            status="extractor_unavailable",
            method="pypdf",
            error="pypdf is not installed; PDF text extraction was skipped.",
        )

    try:
        reader = module_or_error.PdfReader(io.BytesIO(content))
        text_parts: list[str] = []
        remaining = max_chars
        pages_with_text = 0
        page_text_lengths: list[int] = []
        pages_with_struct_parents = 0
        for page_index, page in enumerate(reader.pages):
            if page_index >= MAX_PDF_PAGES_INSPECTED:
                break
            page_text = page.extract_text() or ""
            page_text_lengths.append(len(" ".join(page_text.split())))
            if page_text:
                pages_with_text += 1
                if remaining > 0:
                    text_parts.append(page_text[:remaining])
                    remaining -= len(page_text)
            if page.get("/StructParents") is not None:
                pages_with_struct_parents += 1
        text = _clean_text(" ".join(text_parts), max_chars)
        document_metadata = {
            str(key).lstrip("/"): str(value)
            for key, value in (reader.metadata or {}).items()
            if value is not None
        }
        root = reader.trailer.get("/Root")
        if hasattr(root, "get_object"):
            root = root.get_object()
        root = root or {}
        mark_info = root.get("/MarkInfo") or {}
        if hasattr(mark_info, "get_object"):
            mark_info = mark_info.get_object()
        marked = bool(mark_info.get("/Marked")) if hasattr(mark_info, "get") else False
        structure_tree_present = root.get("/StructTreeRoot") is not None
        page_count = len(reader.pages)
        pages_inspected = len(page_text_lengths)
        pages_without_text = max(pages_inspected - pages_with_text, 0)
        inspection_truncated = pages_inspected < page_count
        ocr_recommended = bool(pages_inspected and pages_with_text == 0)
        pdf_accessibility = {
            "declared_language": str(root.get("/Lang")) if root.get("/Lang") is not None else None,
            "mark_info_present": bool(mark_info),
            "marked_content_indicated": marked,
            "structure_tree_present": structure_tree_present,
            "tagged_pdf_indicated": bool(marked and structure_tree_present),
            "pages_with_struct_parents": pages_with_struct_parents,
            "acroform_present": root.get("/AcroForm") is not None,
            "outlines_present": root.get("/Outlines") is not None,
            "metadata_stream_present": root.get("/Metadata") is not None,
            "encrypted": bool(reader.is_encrypted),
            "inspection_note": (
                "These are structural PDF metadata signals. A tagged-PDF indication does not by itself "
                "prove correct reading order, semantic quality, or complete accessibility."
            ),
        }
        return DocumentExtractionResult(
            status="extracted" if text else "no_text_found",
            method="pypdf",
            text=text or None,
            text_sample=_sample(text, sample_chars),
            text_length=len(text),
            page_count=page_count,
            metadata={
                "document_metadata": document_metadata,
                "text_layer": {
                    "text_source": "embedded_pdf_text_layer",
                    "ocr_performed": False,
                    "pages_with_text": pages_with_text,
                    "pages_without_text": pages_without_text,
                    "pages_inspected": pages_inspected,
                    "inspection_truncated": inspection_truncated,
                    "max_pages_inspected": MAX_PDF_PAGES_INSPECTED,
                    "page_text_lengths": page_text_lengths[:1000],
                    "ocr_recommended": ocr_recommended,
                    "ocr_reason": (
                        "No embedded text was extracted from any PDF page."
                        if ocr_recommended
                        else None
                    ),
                },
                "pdf_accessibility": pdf_accessibility,
            },
        )
    except Exception as error:  # noqa: BLE001 - extraction failure is evidence, not a pipeline crash.
        return DocumentExtractionResult(status="failed", method="pypdf", error=str(error))


def _extract_docx(content: bytes, max_chars: int, sample_chars: int) -> DocumentExtractionResult:
    module_or_error = _optional_module("docx")
    if isinstance(module_or_error, Exception):
        return DocumentExtractionResult(
            status="extractor_unavailable",
            method="python-docx",
            error="python-docx is not installed; DOCX text extraction was skipped.",
        )

    try:
        document = module_or_error.Document(io.BytesIO(content))
        text = _clean_text(" ".join(paragraph.text for paragraph in document.paragraphs), max_chars)
        core = document.core_properties
        metadata = {
            "title": core.title,
            "subject": core.subject,
            "author": core.author,
            "keywords": core.keywords,
            "last_modified_by": core.last_modified_by,
            "created": core.created.isoformat() if core.created else None,
            "modified": core.modified.isoformat() if core.modified else None,
        }
        return DocumentExtractionResult(
            status="extracted" if text else "no_text_found",
            method="python-docx",
            text=text or None,
            text_sample=_sample(text, sample_chars),
            text_length=len(text),
            metadata={
                "document_metadata": {key: value for key, value in metadata.items() if value},
                "text_layer": {"text_source": "docx_document_model", "ocr_performed": False},
            },
        )
    except Exception as error:  # noqa: BLE001 - extraction failure is recorded.
        return DocumentExtractionResult(status="failed", method="python-docx", error=str(error))


def _extract_xlsx(content: bytes, max_chars: int, sample_chars: int) -> DocumentExtractionResult:
    module_or_error = _optional_module("openpyxl")
    if isinstance(module_or_error, Exception):
        return DocumentExtractionResult(
            status="extractor_unavailable",
            method="openpyxl",
            error="openpyxl is not installed; XLSX text extraction was skipped.",
        )

    try:
        workbook = module_or_error.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        text_parts: list[str] = []
        remaining = max_chars
        sheet_metadata: list[dict[str, Any]] = []
        for worksheet in workbook.worksheets:
            sheet_metadata.append(
                {
                    "title": worksheet.title,
                    "max_row": worksheet.max_row,
                    "max_column": worksheet.max_column,
                }
            )
            for row in worksheet.iter_rows(values_only=True):
                if remaining <= 0:
                    break
                row_text = " ".join(str(value) for value in row if value is not None)
                if row_text:
                    text_parts.append(row_text[:remaining])
                    remaining -= len(row_text)
            if remaining <= 0:
                break
        text = _clean_text(" ".join(text_parts), max_chars)
        return DocumentExtractionResult(
            status="extracted" if text else "no_text_found",
            method="openpyxl",
            text=text or None,
            text_sample=_sample(text, sample_chars),
            text_length=len(text),
            metadata={
                "sheet_count": len(workbook.worksheets),
                "sheets": sheet_metadata,
                "text_layer": {"text_source": "xlsx_cell_values", "ocr_performed": False},
            },
        )
    except Exception as error:  # noqa: BLE001 - extraction failure is recorded.
        return DocumentExtractionResult(status="failed", method="openpyxl", error=str(error))


def extract_document_content(
    content: bytes,
    extension: str,
    content_type: str | None = None,
    max_chars: int = 20000,
    sample_chars: int = 4000,
) -> DocumentExtractionResult:
    """Extract bounded document text/metadata without making unsupported claims."""

    normalized_extension = extension.strip(".").lower()
    normalized_type = (content_type or "").lower()

    if (
        normalized_extension in TEXT_EXTENSIONS
        or normalized_type.startswith("text/")
        or "csv" in normalized_type
        or "json" in normalized_type
        or "xml" in normalized_type
    ):
        return _extract_text_bytes(content, max_chars, sample_chars)
    if normalized_extension in PDF_EXTENSIONS or "application/pdf" in normalized_type:
        return _extract_pdf(content, max_chars, sample_chars)
    if normalized_extension in DOCX_EXTENSIONS:
        return _extract_docx(content, max_chars, sample_chars)
    if normalized_extension in XLSX_EXTENSIONS:
        return _extract_xlsx(content, max_chars, sample_chars)
    return DocumentExtractionResult(
        status="unsupported",
        method=None,
        error=f"No extractor is configured for extension '{normalized_extension or 'unknown'}'.",
    )
