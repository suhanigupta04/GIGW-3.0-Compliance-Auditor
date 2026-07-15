from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Callable
from urllib.parse import urljoin, urlsplit
from datetime import UTC, datetime

import httpx

from app.core.config import get_settings
from app.core.enums import AuditMode
from app.crawler.url_policy import DnsResolver, evaluate_dns_policy, evaluate_url_policy, resolve_hostname_addresses
from app.documents.extractor import extract_document_content


SAFE_NAME_PATTERN = re.compile(r"[^a-zA-Z0-9._-]+")


@dataclass(frozen=True)
class DocumentFetchConfig:
    audit_mode: AuditMode = AuditMode.READINESS
    max_documents: int = 25
    timeout_seconds: float = 30.0
    max_total_seconds: float = 180.0
    max_redirects: int = 10
    max_document_bytes: int = 10 * 1024 * 1024
    max_extracted_text_chars: int = 20_000
    text_sample_chars: int = 4_000
    max_retries: int = 2
    retry_backoff_seconds: float = 0.5
    max_retry_after_seconds: float = 30.0
    retry_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)
    validate_public_dns: bool = True
    user_agent: str = field(default_factory=lambda: get_settings().crawler_user_agent)
    dns_resolver: DnsResolver = resolve_hostname_addresses

    def __post_init__(self) -> None:
        if self.max_documents < 0:
            raise ValueError("max_documents must be zero or greater.")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if self.max_total_seconds <= 0:
            raise ValueError("max_total_seconds must be greater than zero.")
        if self.max_redirects < 0:
            raise ValueError("max_redirects must be zero or greater.")
        if self.max_document_bytes < 1024:
            raise ValueError("max_document_bytes must be at least 1024 bytes.")
        if self.max_extracted_text_chars < 1:
            raise ValueError("max_extracted_text_chars must be greater than zero.")
        if self.text_sample_chars < 1:
            raise ValueError("text_sample_chars must be greater than zero.")
        if self.max_retries < 0:
            raise ValueError("max_retries must be zero or greater.")
        if self.retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be zero or greater.")
        if self.max_retry_after_seconds < 0:
            raise ValueError("max_retry_after_seconds must be zero or greater.")


@dataclass(frozen=True)
class DocumentFetchResult:
    document_id: str
    url: str
    source_page_url: str | None
    status: str
    final_url: str | None = None
    local_path: str | None = None
    http_status_code: int | None = None
    content_type: str | None = None
    bytes: int = 0
    sha256: str | None = None
    error: str | None = None
    text_sample: str | None = None
    content_extracted: bool = False
    extraction_method: str | None = None
    extraction_status: str | None = None
    extraction_error: str | None = None
    extracted_text_length: int = 0
    page_count: int | None = None
    extraction_metadata: dict[str, Any] = field(default_factory=dict)
    text_artifact_path: str | None = None
    extraction_artifact_path: str | None = None
    redirect_chain: list[dict[str, Any]] = field(default_factory=list)
    response_headers: dict[str, str] = field(default_factory=dict)
    declared_extension: str | None = None
    detected_extension: str | None = None
    content_type_mismatch: bool = False
    fetched_at: str | None = None
    fetch_attempts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "url": self.url,
            "final_url": self.final_url,
            "source_page_url": self.source_page_url,
            "status": self.status,
            "local_path": self.local_path,
            "http_status_code": self.http_status_code,
            "content_type": self.content_type,
            "bytes": self.bytes,
            "sha256": self.sha256,
            "error": self.error,
            "text_sample": self.text_sample,
            "content_extracted": self.content_extracted,
            "extraction_method": self.extraction_method,
            "extraction_status": self.extraction_status,
            "extraction_error": self.extraction_error,
            "extracted_text_length": self.extracted_text_length,
            "page_count": self.page_count,
            "extraction_metadata": self.extraction_metadata,
            "text_artifact_path": self.text_artifact_path,
            "extraction_artifact_path": self.extraction_artifact_path,
            "redirect_chain": self.redirect_chain,
            "redirect_hop_count": len(self.redirect_chain),
            "response_headers": self.response_headers,
            "declared_extension": self.declared_extension,
            "detected_extension": self.detected_extension,
            "content_type_mismatch": self.content_type_mismatch,
            "fetched_at": self.fetched_at,
            "fetch_attempts": self.fetch_attempts,
            "fetch_attempt_count": len(self.fetch_attempts),
        }


def _safe_file_name(document: dict[str, Any], fallback_index: int) -> str:
    document_id = str(document.get("document_id") or f"document-{fallback_index}")
    extension = str(document.get("extension") or "").strip(".").lower()
    stem = SAFE_NAME_PATTERN.sub("-", document_id).strip("-._") or f"document-{fallback_index}"
    if extension and not stem.lower().endswith(f".{extension}"):
        return f"{stem}.{extension}"
    return stem


def _blocked_result(document: dict[str, Any], status: str, error: str) -> DocumentFetchResult:
    return DocumentFetchResult(
        document_id=str(document.get("document_id") or document.get("url")),
        url=str(document.get("url") or ""),
        final_url=None,
        source_page_url=document.get("source_page_url"),
        status=status,
        error=error,
    )


def _extension_from_document(document: dict[str, Any], url: str) -> str:
    explicit_extension = str(document.get("extension") or "").strip(".").lower()
    if explicit_extension:
        return explicit_extension
    path = urlsplit(url).path
    if "." not in path.rsplit("/", 1)[-1]:
        return ""
    return path.rsplit(".", 1)[-1].lower()


def _detect_extension(content: bytes, content_type: str | None) -> str:
    normalized_type = (content_type or "").lower()
    if content.startswith(b"%PDF-") or "application/pdf" in normalized_type:
        return "pdf"
    if content.startswith(b"PK\x03\x04"):
        return "zip_container"
    if content.startswith((b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",)):
        return "legacy_office"
    if normalized_type.startswith("text/html") or content.lstrip()[:32].lower().startswith(
        (b"<!doctype html", b"<html")
    ):
        return "html"
    if normalized_type.startswith("text/"):
        return "text"
    return "unknown"


def _document_response_headers(headers: httpx.Headers) -> dict[str, str]:
    allowed = {
        "content-type",
        "content-length",
        "content-disposition",
        "last-modified",
        "etag",
        "cache-control",
    }
    return {key.lower(): value for key, value in headers.items() if key.lower() in allowed}


def _retry_delay(response: httpx.Response | None, config: DocumentFetchConfig, retry_index: int) -> float:
    retry_after = (response.headers.get("retry-after") if response is not None else None) or ""
    try:
        retry_after_seconds = float(retry_after)
    except ValueError:
        retry_after_seconds = 0.0
    if retry_after_seconds > 0:
        return min(retry_after_seconds, config.max_retry_after_seconds)
    return config.retry_backoff_seconds * (2 ** retry_index)


def _fetch_document(
    client: httpx.Client,
    document: dict[str, Any],
    output_dir: Path,
    config: DocumentFetchConfig,
    index: int,
    started_at: float,
    should_cancel: Callable[[], bool] | None = None,
) -> DocumentFetchResult:
    url = str(document.get("url") or "").strip()
    if not url:
        return _blocked_result(document, "skipped", "Document URL is empty.")

    response: httpx.Response | None = None
    current_url = url
    visited_urls: set[str] = set()
    redirect_chain: list[dict[str, Any]] = []
    fetch_attempts: list[dict[str, Any]] = []
    try:
        for _redirect_count in range(config.max_redirects + 1):
            if should_cancel and should_cancel():
                return _blocked_result(document, "cancelled", "Document fetch cancellation was requested.")
            if monotonic() - started_at > config.max_total_seconds:
                return _blocked_result(document, "timeout", f"Document fetch exceeded total budget of {config.max_total_seconds} seconds.")
            if current_url in visited_urls:
                return _blocked_result(document, "blocked", "Redirect loop detected while fetching document.")
            visited_urls.add(current_url)
            policy = evaluate_url_policy(current_url, config.audit_mode)
            if not policy.fetch_allowed:
                return _blocked_result(document, "blocked", f"Redirect target blocked by URL policy: {policy.reason}")
            if config.validate_public_dns:
                dns_policy = evaluate_dns_policy(policy.hostname, config.audit_mode, config.dns_resolver)
                if not dns_policy.fetch_allowed:
                    return _blocked_result(
                        document,
                        "blocked",
                        f"Redirect target failed DNS safety check: {dns_policy.reason}",
                    )

            redirected = False
            for retry_index in range(config.max_retries + 1):
                if should_cancel and should_cancel():
                    return _blocked_result(document, "cancelled", "Document fetch cancellation was requested.")
                if monotonic() - started_at > config.max_total_seconds:
                    return _blocked_result(
                        document,
                        "timeout",
                        f"Document fetch exceeded total budget of {config.max_total_seconds} seconds.",
                    )
                try:
                    with client.stream(
                        "GET",
                        current_url,
                        headers={
                            "User-Agent": config.user_agent,
                            "Accept": "application/pdf,application/octet-stream,text/plain,text/csv,*/*;q=0.8",
                            "Accept-Encoding": "identity",
                        },
                        follow_redirects=False,
                    ) as active_response:
                        response = active_response
                        will_retry = (
                            active_response.status_code in config.retry_status_codes
                            and retry_index < config.max_retries
                        )
                        delay_seconds = _retry_delay(active_response, config, retry_index) if will_retry else 0.0
                        fetch_attempts.append(
                            {
                                "url": current_url,
                                "attempt": retry_index + 1,
                                "http_status_code": active_response.status_code,
                                "will_retry": will_retry,
                                "retry_delay_seconds": delay_seconds,
                            }
                        )
                        if will_retry:
                            active_response.close()
                            if delay_seconds > 0:
                                sleep(delay_seconds)
                            continue
                        if active_response.status_code in {301, 302, 303, 307, 308}:
                            location = active_response.headers.get("location")
                            if not location:
                                return DocumentFetchResult(
                                    document_id=str(document.get("document_id") or url),
                                    url=url,
                                    final_url=current_url,
                                    source_page_url=document.get("source_page_url"),
                                    status="failed",
                                    http_status_code=active_response.status_code,
                                    content_type=active_response.headers.get("content-type"),
                                    error="Redirect response did not include a Location header.",
                                    fetch_attempts=fetch_attempts,
                                )
                            next_url = urljoin(str(active_response.url), location)
                            redirect_chain.append(
                                {
                                    "from_url": str(active_response.url),
                                    "to_url": next_url,
                                    "http_status_code": active_response.status_code,
                                }
                            )
                            current_url = next_url
                            redirected = True
                            break
                        chunks: list[bytes] = []
                        total_bytes = 0
                        for chunk in active_response.iter_bytes():
                            if should_cancel and should_cancel():
                                return DocumentFetchResult(
                                    document_id=str(document.get("document_id") or url),
                                    url=url,
                                    final_url=current_url,
                                    source_page_url=document.get("source_page_url"),
                                    status="cancelled",
                                    http_status_code=active_response.status_code,
                                    content_type=active_response.headers.get("content-type"),
                                    bytes=total_bytes,
                                    error="Document fetch cancellation was requested.",
                                    fetch_attempts=fetch_attempts,
                                )
                            total_bytes += len(chunk)
                            if total_bytes > config.max_document_bytes:
                                return DocumentFetchResult(
                                    document_id=str(document.get("document_id") or url),
                                    url=url,
                                    final_url=current_url,
                                    source_page_url=document.get("source_page_url"),
                                    status="too_large",
                                    http_status_code=active_response.status_code,
                                    content_type=active_response.headers.get("content-type"),
                                    bytes=total_bytes,
                                    error=f"Document exceeded configured byte limit of {config.max_document_bytes}.",
                                    fetch_attempts=fetch_attempts,
                                )
                            chunks.append(chunk)
                        content = b"".join(chunks)
                        break
                except (
                    httpx.TimeoutException,
                    httpx.ConnectError,
                    httpx.ReadError,
                    httpx.RemoteProtocolError,
                    httpx.NetworkError,
                ) as error:
                    will_retry = retry_index < config.max_retries
                    delay_seconds = _retry_delay(None, config, retry_index) if will_retry else 0.0
                    fetch_attempts.append(
                        {
                            "url": current_url,
                            "attempt": retry_index + 1,
                            "error": str(error),
                            "will_retry": will_retry,
                            "retry_delay_seconds": delay_seconds,
                        }
                    )
                    if will_retry:
                        if delay_seconds > 0:
                            sleep(delay_seconds)
                        continue
                    raise
            if redirected:
                continue
            break
        else:
            return _blocked_result(document, "blocked", f"Redirect limit exceeded ({config.max_redirects}).")
    except httpx.TimeoutException as error:
        return _blocked_result(document, "timeout", str(error))
    except httpx.HTTPError as error:
        return _blocked_result(document, "failed", str(error))

    if response is None:
        return _blocked_result(document, "failed", "No response was returned.")
    if response.status_code >= 400:
        return DocumentFetchResult(
            document_id=str(document.get("document_id") or url),
            url=url,
            final_url=current_url,
            source_page_url=document.get("source_page_url"),
            status="failed",
            http_status_code=response.status_code,
            content_type=response.headers.get("content-type"),
            error=f"HTTP status {response.status_code}",
            redirect_chain=redirect_chain,
            response_headers=_document_response_headers(response.headers),
            fetch_attempts=fetch_attempts,
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    local_path = output_dir / _safe_file_name(document, index)
    local_path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    extension = _extension_from_document(document, url)
    detected_extension = _detect_extension(content, response.headers.get("content-type"))
    extraction_extension = extension
    if detected_extension == "html":
        extraction_extension = "html"
    elif detected_extension == "pdf":
        extraction_extension = "pdf"
    content_type_mismatch = bool(
        extension
        and detected_extension not in {"unknown", "zip_container", "legacy_office"}
        and not (
            extension == detected_extension
            or (extension in {"txt", "csv", "rtf"} and detected_extension == "text")
            or (extension in {"docx", "xlsx", "pptx"} and detected_extension == "zip_container")
            or (extension in {"doc", "xls", "ppt"} and detected_extension == "legacy_office")
        )
    )
    extraction = extract_document_content(
        content,
        extraction_extension,
        response.headers.get("content-type"),
        max_chars=config.max_extracted_text_chars,
        sample_chars=config.text_sample_chars,
    )
    extraction_artifact_path = local_path.with_name(f"{local_path.name}.extraction.json")
    text_artifact_path: Path | None = None
    if extraction.text:
        text_artifact_path = local_path.with_name(f"{local_path.name}.text.txt")
        text_artifact_path.write_text(extraction.text, encoding="utf-8")
    extraction_payload = extraction.to_dict()
    extraction_payload["text_artifact_path"] = str(text_artifact_path) if text_artifact_path else None
    extraction_artifact_path.write_text(
        json.dumps(extraction_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return DocumentFetchResult(
        document_id=str(document.get("document_id") or url),
        url=url,
        final_url=current_url,
        source_page_url=document.get("source_page_url"),
        status="fetched",
        local_path=str(local_path),
        http_status_code=response.status_code,
        content_type=response.headers.get("content-type"),
        bytes=len(content),
        sha256=digest,
        text_sample=extraction.text_sample,
        content_extracted=extraction.content_extracted,
        extraction_method=extraction.method,
        extraction_status=extraction.status,
        extraction_error=extraction.error,
        extracted_text_length=extraction.text_length,
        page_count=extraction.page_count,
        extraction_metadata=extraction.metadata,
        text_artifact_path=str(text_artifact_path) if text_artifact_path else None,
        extraction_artifact_path=str(extraction_artifact_path),
        redirect_chain=redirect_chain,
        response_headers=_document_response_headers(response.headers),
        declared_extension=extension or None,
        detected_extension=detected_extension,
        content_type_mismatch=content_type_mismatch,
        fetched_at=datetime.now(UTC).isoformat(),
        fetch_attempts=fetch_attempts,
    )


def fetch_document_evidence(
    document_evidence_plan: dict[str, Any] | None,
    output_dir: str | Path,
    config: DocumentFetchConfig | None = None,
    transport: httpx.BaseTransport | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    config = config or DocumentFetchConfig()
    documents = [
        document
        for document in (document_evidence_plan or {}).get("documents", [])[: config.max_documents]
        if isinstance(document, dict)
    ]
    output_path = Path(output_dir)
    results: list[dict[str, Any]] = []
    started_at = monotonic()
    stopped_reason: str | None = None
    with httpx.Client(timeout=config.timeout_seconds, transport=transport) as client:
        for index, document in enumerate(documents, start=1):
            if should_cancel and should_cancel():
                stopped_reason = "cancel_requested"
                break
            if monotonic() - started_at > config.max_total_seconds:
                stopped_reason = "time_budget_exceeded"
                break
            result = _fetch_document(
                client,
                document,
                output_path,
                config,
                index,
                started_at,
                should_cancel,
            ).to_dict()
            if result.get("status") == "cancelled":
                stopped_reason = "cancel_requested"
                results.append(result)
                break
            results.append(result)

    fetched_count = sum(1 for result in results if result["status"] == "fetched")
    extracted_count = sum(1 for result in results if result.get("content_extracted"))
    extraction_status_counts = Counter(
        result.get("extraction_status") or "not_attempted"
        for result in results
    )
    pdf_documents = [
        result
        for result in results
        if (result.get("extraction_metadata") or {}).get("pdf_accessibility") is not None
    ]
    ocr_recommended_documents = [
        result
        for result in results
        if ((result.get("extraction_metadata") or {}).get("text_layer") or {}).get("ocr_recommended")
    ]
    ocr_performed_documents = [
        result
        for result in results
        if ((result.get("extraction_metadata") or {}).get("text_layer") or {}).get("ocr_performed")
    ]
    return {
        "schema_version": "1.0",
        "status": (
            "not_applicable"
            if not documents
            else "cancelled"
            if stopped_reason == "cancel_requested"
            else "partial"
            if stopped_reason
            else "completed"
        ),
        "documents": results,
        "summary": {
            "planned_count": len(documents),
            "attempted_count": len(results),
            "processed_count": len(results),
            "remaining_count": max(len(documents) - len(results), 0),
            "fetched_count": fetched_count,
            "content_extracted_count": extracted_count,
            "extracted_text_artifact_count": sum(1 for result in results if result.get("text_artifact_path")),
            "extraction_status_counts": dict(extraction_status_counts),
            "pdf_inspected_count": len(pdf_documents),
            "tagged_pdf_indicated_count": sum(
                1
                for result in pdf_documents
                if ((result.get("extraction_metadata") or {}).get("pdf_accessibility") or {}).get("tagged_pdf_indicated")
            ),
            "pdf_language_declared_count": sum(
                1
                for result in pdf_documents
                if ((result.get("extraction_metadata") or {}).get("pdf_accessibility") or {}).get("declared_language")
            ),
            "ocr_recommended_count": len(ocr_recommended_documents),
            "ocr_performed_count": len(ocr_performed_documents),
            "content_type_mismatch_count": sum(1 for result in results if result.get("content_type_mismatch")),
            "failed_count": sum(1 for result in results if result["status"] not in {"fetched"}),
            "max_documents": config.max_documents,
            "max_document_bytes": config.max_document_bytes,
            "max_total_seconds": config.max_total_seconds,
            "max_retries": config.max_retries,
            "retried_document_count": sum(
                1 for result in results if int(result.get("fetch_attempt_count") or 0) > 1
            ),
            "stopped_reason": stopped_reason,
            "document_fetch_note": (
                "Document files are safely downloaded, hashed and passed through bounded extractors. "
                "Unsupported formats and unavailable parsers are reported explicitly. PDF structural metadata "
                "and text-layer coverage are inspected conservatively; OCR is only reported when a real OCR engine runs."
            ),
        },
    }
