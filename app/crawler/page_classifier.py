from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit


PAGE_TYPE_KEYWORDS = {
    "about": ("about", "about us", "organisation", "organization", "profile"),
    "contact": ("contact", "contact us", "directory", "telephone", "email"),
    "feedback": ("feedback", "suggestion"),
    "help": ("help", "faq", "frequently asked", "support"),
    "sitemap": ("sitemap", "site map", "site-map"),
    "search": ("search",),
    "accessibility": ("accessibility", "screen reader"),
    "privacy": ("privacy", "privacy policy"),
    "terms": ("terms", "terms of use", "terms and conditions", "copyright"),
    "grievance": ("grievance", "complaint", "public grievance"),
    "services": ("service", "services", "scheme", "schemes", "apply", "application"),
    "documents": ("document", "documents", "download", "downloads", "publication", "report", "acts", "rules"),
    "announcement": ("announcement", "announcements", "notice board"),
    "circular": ("circular", "circulars"),
    "form": ("form", "forms", "application form"),
    "notification": ("notification", "notifications"),
    "press_release": ("press release", "press releases", "press-release"),
    "recruitment": ("recruitment", "vacancy", "vacancies", "career", "jobs"),
    "scheme": ("scheme", "schemes"),
    "tender": ("tender", "tenders", "eprocurement", "procurement", "bid", "bids"),
    "hindi": ("hindi", "हिन्दी", "हिंदी"),
}


@dataclass(frozen=True)
class PageClassification:
    primary_type: str
    page_types: list[str]
    confidence: float
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "primary_type": self.primary_type,
            "page_types": self.page_types,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }


def _haystack(url: str, signals: dict[str, Any]) -> str:
    parsed = urlsplit(url)
    path = PurePosixPath(parsed.path or "/")
    parts = " ".join(part.replace("-", " ").replace("_", " ") for part in path.parts)
    title = signals.get("title") or ""
    headings = " ".join(str(heading.get("text") or "") for heading in signals.get("headings") or [])
    # Shared navigation and footer text commonly mention About, Contact, Help,
    # and Home on every page. Restrict classification to page-owned identity
    # signals so common templates do not make every page the same type.
    return f"{parsed.netloc} {parts} {title} {headings}".lower()


def _is_homepage(url: str) -> bool:
    parsed = urlsplit(url)
    normalized_path = (parsed.path or "/").strip("/")
    return normalized_path == ""


def classify_page(url: str, signals: dict[str, Any]) -> PageClassification:
    text = _haystack(url, signals)
    matched_types: list[str] = []
    evidence: list[str] = []

    if _is_homepage(url):
        matched_types.append("homepage")
        evidence.append("URL path is root.")

    for page_type, keywords in PAGE_TYPE_KEYWORDS.items():
        for keyword in keywords:
            if keyword.lower() in text:
                if page_type not in matched_types:
                    matched_types.append(page_type)
                evidence.append(f"Matched keyword '{keyword}' for {page_type}.")
                break

    if signals.get("file_links") and "documents" not in matched_types:
        matched_types.append("documents")
        evidence.append("Page contains downloadable document links.")
    if signals.get("forms") and "services" not in matched_types:
        matched_types.append("services")
        evidence.append("Page contains forms.")
    if signals.get("has_search") and "search" not in matched_types:
        matched_types.append("search")
        evidence.append("Page exposes search signals.")
    if signals.get("hindi_content_present") and "hindi" not in matched_types:
        matched_types.append("hindi")
        evidence.append("Page contains Devanagari text.")

    primary_type = matched_types[0] if matched_types else "content"
    confidence = 0.95 if primary_type == "homepage" else 0.85 if matched_types else 0.55
    return PageClassification(
        primary_type=primary_type,
        page_types=matched_types or ["content"],
        confidence=confidence,
        evidence=evidence[:10],
    )
