from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SECURITY_HEADERS = {
    "strict-transport-security": {
        "label": "HTTP Strict Transport Security",
        "importance": "critical",
        "note": "Required to reduce downgrade and protocol-stripping risk on HTTPS sites.",
    },
    "content-security-policy": {
        "label": "Content Security Policy",
        "importance": "major",
        "note": "Helps reduce script injection and mixed-content risk when configured correctly.",
    },
    "x-frame-options": {
        "label": "Clickjacking protection",
        "importance": "major",
        "note": "Legacy clickjacking protection; CSP frame-ancestors is preferred when available.",
    },
    "x-content-type-options": {
        "label": "MIME sniffing protection",
        "importance": "major",
        "note": "Prevents browsers from MIME-sniffing responses away from declared content type.",
    },
    "referrer-policy": {
        "label": "Referrer policy",
        "importance": "minor",
        "note": "Controls how much URL referrer information leaves the site.",
    },
    "permissions-policy": {
        "label": "Browser permissions policy",
        "importance": "minor",
        "note": "Limits access to browser capabilities such as camera, microphone or geolocation.",
    },
}


@dataclass(frozen=True)
class SecurityHeaderPageEvidence:
    page_url: str
    present: dict[str, str] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "page_url": self.page_url,
            "present": self.present,
            "missing": self.missing,
        }


def collect_security_header_evidence(crawl: dict[str, Any] | None) -> dict[str, Any]:
    pages = (crawl or {}).get("pages") or []
    completed_pages = [
        page
        for page in pages
        if isinstance(page, dict) and page.get("status") == "completed"
    ]
    page_evidence: list[SecurityHeaderPageEvidence] = []
    present_counts = {header: 0 for header in SECURITY_HEADERS}
    missing_counts = {header: 0 for header in SECURITY_HEADERS}

    for page in completed_pages:
        headers = {
            str(key).lower(): str(value)
            for key, value in (page.get("headers") or {}).items()
        }
        present = {
            header: headers[header]
            for header in SECURITY_HEADERS
            if headers.get(header)
        }
        missing = [
            header
            for header in SECURITY_HEADERS
            if not headers.get(header)
        ]
        for header in present:
            present_counts[header] += 1
        for header in missing:
            missing_counts[header] += 1
        page_evidence.append(
            SecurityHeaderPageEvidence(
                page_url=page.get("final_url") or page.get("requested_url") or "",
                present=present,
                missing=missing,
            )
        )

    return {
        "schema_version": "1.0",
        "status": "completed" if completed_pages else "not_available",
        "checked_page_count": len(completed_pages),
        "expected_headers": SECURITY_HEADERS,
        "present_counts": present_counts,
        "missing_counts": missing_counts,
        "pages": [item.to_dict() for item in page_evidence],
        "summary": {
            "all_pages_hsts": (
                bool(completed_pages)
                and missing_counts["strict-transport-security"] == 0
            ),
            "all_pages_csp": (
                bool(completed_pages)
                and missing_counts["content-security-policy"] == 0
            ),
            "security_header_note": (
                "Passive header evidence records whether expected browser security headers "
                "were present in crawled HTTP responses. It does not prove policy quality."
            ),
        },
    }
