import httpx
import io
from pypdf import PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

from app.core.enums import AuditMode
from app.documents.fetcher import DocumentFetchConfig, fetch_document_evidence


def _blank_tagged_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.root_object.update(
        {
            NameObject("/Lang"): TextStringObject("en-IN"),
            NameObject("/MarkInfo"): DictionaryObject({NameObject("/Marked"): BooleanObject(True)}),
            NameObject("/StructTreeRoot"): DictionaryObject(),
        }
    )
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_fetch_document_evidence_downloads_and_hashes_document(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://example.gov.in/docs/report.txt"
        return httpx.Response(
            200,
            content=b"Annual report text",
            headers={"content-type": "text/plain"},
        )

    plan = {
        "documents": [
            {
                "document_id": "doc_report",
                "url": "https://example.gov.in/docs/report.txt",
                "source_page_url": "https://example.gov.in/",
                "extension": "txt",
            }
        ]
    }

    result = fetch_document_evidence(
        plan,
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(handler),
    )

    document = result["documents"][0]
    assert result["summary"]["fetched_count"] == 1
    assert result["summary"]["content_extracted_count"] == 1
    assert document["status"] == "fetched"
    assert document["sha256"]
    assert document["text_sample"] == "Annual report text"
    assert document["extraction_status"] == "extracted"
    assert document["extraction_method"] == "utf8_text_extraction"
    assert document["extracted_text_length"] == len("Annual report text")
    assert document["text_artifact_path"]
    assert document["extraction_artifact_path"]
    assert tmp_path.joinpath("doc_report.txt").exists()
    assert tmp_path.joinpath("doc_report.txt.text.txt").read_text(encoding="utf-8") == "Annual report text"
    assert tmp_path.joinpath("doc_report.txt.extraction.json").exists()


def test_fetch_document_evidence_enforces_size_limit(tmp_path) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 2048)

    plan = {
        "documents": [
            {
                "document_id": "doc_large",
                "url": "https://example.gov.in/docs/large.pdf",
                "source_page_url": "https://example.gov.in/",
                "extension": "pdf",
            }
        ]
    }

    result = fetch_document_evidence(
        plan,
        tmp_path,
        DocumentFetchConfig(
            audit_mode=AuditMode.READINESS,
            validate_public_dns=False,
            max_document_bytes=1024,
        ),
        transport=httpx.MockTransport(handler),
    )

    assert result["documents"][0]["status"] == "too_large"
    assert result["summary"]["failed_count"] == 1
    assert not list(tmp_path.iterdir())


def test_fetch_document_evidence_blocks_unsafe_url(tmp_path) -> None:
    result = fetch_document_evidence(
        {
            "documents": [
                {
                    "document_id": "doc_file",
                    "url": "file:///secret.pdf",
                    "extension": "pdf",
                }
            ]
        },
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
    )

    assert result["documents"][0]["status"] == "blocked"
    assert result["summary"]["failed_count"] == 1


def test_fetch_document_evidence_records_unsupported_extraction(tmp_path) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"\x89PNG\r\n",
            headers={"content-type": "image/png"},
        )

    plan = {
        "documents": [
            {
                "document_id": "doc_image",
                "url": "https://example.gov.in/docs/chart.png",
                "source_page_url": "https://example.gov.in/",
                "extension": "png",
            }
        ]
    }

    result = fetch_document_evidence(
        plan,
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(handler),
    )

    document = result["documents"][0]

    assert document["status"] == "fetched"
    assert document["content_extracted"] is False
    assert document["extraction_status"] == "unsupported"
    assert document["extraction_artifact_path"]
    assert result["summary"]["extraction_status_counts"] == {"unsupported": 1}


def test_fetch_document_evidence_inspects_pdf_structure_and_truthfully_flags_ocr_need(tmp_path) -> None:
    pdf_bytes = _blank_tagged_pdf()
    plan = {
        "documents": [
            {
                "document_id": "doc_pdf",
                "url": "https://example.gov.in/docs/report.pdf",
                "source_page_url": "https://example.gov.in/",
                "extension": "pdf",
            }
        ]
    }

    result = fetch_document_evidence(
        plan,
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                content=pdf_bytes,
                headers={"content-type": "application/pdf"},
                request=request,
            )
        ),
    )

    document = result["documents"][0]
    pdf_accessibility = document["extraction_metadata"]["pdf_accessibility"]
    text_layer = document["extraction_metadata"]["text_layer"]

    assert document["extraction_status"] == "no_text_found"
    assert pdf_accessibility["declared_language"] == "en-IN"
    assert pdf_accessibility["marked_content_indicated"] is True
    assert pdf_accessibility["structure_tree_present"] is True
    assert pdf_accessibility["tagged_pdf_indicated"] is True
    assert "does not by itself prove" in pdf_accessibility["inspection_note"]
    assert text_layer["ocr_performed"] is False
    assert text_layer["ocr_recommended"] is True
    assert result["summary"]["pdf_inspected_count"] == 1
    assert result["summary"]["tagged_pdf_indicated_count"] == 1
    assert result["summary"]["pdf_language_declared_count"] == 1
    assert result["summary"]["ocr_recommended_count"] == 1
    assert result["summary"]["ocr_performed_count"] == 0


def test_fetch_document_evidence_validates_redirect_targets(tmp_path) -> None:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        return httpx.Response(
            302,
            headers={"location": "http://localhost/private.pdf"},
            request=request,
        )

    result = fetch_document_evidence(
        {
            "documents": [
                {
                    "document_id": "doc_redirect",
                    "url": "https://example.gov.in/docs/report.pdf",
                    "extension": "pdf",
                }
            ]
        },
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(handler),
    )

    assert requests == ["https://example.gov.in/docs/report.pdf"]
    assert result["documents"][0]["status"] == "blocked"
    assert "Redirect target blocked" in result["documents"][0]["error"]
    assert result["summary"]["failed_count"] == 1


def test_fetch_document_evidence_preserves_redirects_and_detects_html_masquerading_as_pdf(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/docs/report.pdf":
            return httpx.Response(302, headers={"location": "/download?id=report"}, request=request)
        return httpx.Response(
            200,
            content=b"<!doctype html><html><title>Error</title><p>Document unavailable</p></html>",
            headers={"content-type": "text/html", "content-disposition": "inline"},
            request=request,
        )

    result = fetch_document_evidence(
        {
            "documents": [
                {
                    "document_id": "doc_mismatch",
                    "url": "https://example.gov.in/docs/report.pdf",
                    "extension": "pdf",
                }
            ]
        },
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(handler),
    )

    document = result["documents"][0]
    assert document["status"] == "fetched"
    assert document["redirect_hop_count"] == 1
    assert document["redirect_chain"][0]["to_url"] == "https://example.gov.in/download?id=report"
    assert document["declared_extension"] == "pdf"
    assert document["detected_extension"] == "html"
    assert document["content_type_mismatch"] is True
    assert document["extraction_method"] == "utf8_text_extraction"
    assert document["response_headers"]["content-disposition"] == "inline"
    assert document["fetched_at"]
    assert result["summary"]["content_type_mismatch_count"] == 1


def test_fetch_document_evidence_preserves_partial_results_when_cancelled(tmp_path) -> None:
    plan = {
        "documents": [
            {
                "document_id": "doc_first",
                "url": "https://example.gov.in/docs/first.txt",
                "extension": "txt",
            },
            {
                "document_id": "doc_second",
                "url": "https://example.gov.in/docs/second.txt",
                "extension": "txt",
            },
        ]
    }
    cancel_checks = {"count": 0}

    def should_cancel() -> bool:
        cancel_checks["count"] += 1
        return cancel_checks["count"] >= 4

    result = fetch_document_evidence(
        plan,
        tmp_path,
        DocumentFetchConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, content=b"text", request=request)),
        should_cancel=should_cancel,
    )

    assert result["status"] == "cancelled"
    assert result["summary"]["planned_count"] == 2
    assert result["summary"]["processed_count"] == 1
    assert result["summary"]["remaining_count"] == 1
    assert result["summary"]["stopped_reason"] == "cancel_requested"


def test_fetch_document_evidence_retries_temporary_failures_and_records_attempts(tmp_path) -> None:
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(
                503,
                headers={"retry-after": "0"},
                content=b"temporarily unavailable",
                request=request,
            )
        return httpx.Response(
            200,
            headers={"content-type": "text/plain"},
            content=b"available document",
            request=request,
        )

    result = fetch_document_evidence(
        {
            "documents": [
                {
                    "document_id": "doc_retry",
                    "url": "https://example.gov.in/docs/retry.txt",
                    "extension": "txt",
                }
            ]
        },
        tmp_path,
        DocumentFetchConfig(
            audit_mode=AuditMode.READINESS,
            validate_public_dns=False,
            retry_backoff_seconds=0.0,
        ),
        transport=httpx.MockTransport(handler),
    )

    document = result["documents"][0]
    assert document["status"] == "fetched"
    assert document["fetch_attempt_count"] == 2
    assert document["fetch_attempts"][0]["will_retry"] is True
    assert result["summary"]["retried_document_count"] == 1
