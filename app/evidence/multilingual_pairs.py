from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any
from urllib.parse import urldefrag, urljoin, urlsplit, urlunsplit


LANGUAGE_NAME_HINTS = {
    "assamese": "as",
    "অসমীয়া": "as",
    "bengali": "bn",
    "বাংলা": "bn",
    "english": "en",
    "gujarati": "gu",
    "ગુજરાતી": "gu",
    "hindi": "hi",
    "हिंदी": "hi",
    "हिन्दी": "hi",
    "kannada": "kn",
    "ಕನ್ನಡ": "kn",
    "malayalam": "ml",
    "മലയാളം": "ml",
    "marathi": "mr",
    "मराठी": "mr",
    "odia": "or",
    "oriya": "or",
    "ଓଡ଼ିଆ": "or",
    "punjabi": "pa",
    "ਪੰਜਾਬੀ": "pa",
    "tamil": "ta",
    "தமிழ்": "ta",
    "telugu": "te",
    "తెలుగు": "te",
    "urdu": "ur",
    "اردو": "ur",
}


def _normalize_url(url: str | None, base_url: str | None = None) -> str | None:
    if not url:
        return None
    absolute, _fragment = urldefrag(urljoin(base_url or "", str(url).strip()))
    parsed = urlsplit(absolute)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            parsed.query,
            "",
        )
    )


def _normalize_language(value: Any) -> str | None:
    language = str(value or "").strip().lower().replace("_", "-")
    return language.split("-", 1)[0] or None


def _language_hint(link: dict[str, Any]) -> tuple[str | None, str, float]:
    hreflang = _normalize_language(link.get("hreflang"))
    if hreflang:
        return hreflang, "hreflang", 0.99 if link.get("source") == "link_alternate" else 0.97
    element_language = _normalize_language(link.get("lang"))
    if element_language:
        return element_language, "element_lang", 0.9
    haystack = " ".join(
        str(link.get(key) or "")
        for key in ("text", "title", "aria_label", "context")
    ).casefold()
    for name, code in LANGUAGE_NAME_HINTS.items():
        if name.casefold() in haystack:
            return code, "link_text", 0.78
    return None, "language_link_candidate", 0.6


def _page_url(page: dict[str, Any]) -> str | None:
    return _normalize_url(page.get("final_url") or page.get("requested_url"))


def _page_language(page: dict[str, Any] | None) -> str | None:
    return _normalize_language(((page or {}).get("signals") or {}).get("language"))


def _pair_id(source_url: str, target_url: str, target_language: str | None) -> str:
    payload = f"{source_url}\n{target_url}\n{target_language or ''}".encode("utf-8")
    return f"MLP-{hashlib.sha256(payload).hexdigest()[:16]}"


def build_multilingual_pair_manifest(*crawls: dict[str, Any] | None) -> dict[str, Any]:
    pages = [
        page
        for crawl in crawls
        for page in (crawl or {}).get("pages") or []
        if isinstance(page, dict)
    ]
    page_index: dict[str, dict[str, Any]] = {}
    for page in pages:
        for candidate_url in (page.get("final_url"), page.get("requested_url")):
            normalized = _normalize_url(candidate_url)
            if normalized:
                existing = page_index.get(normalized)
                if not existing or existing.get("status") != "completed" or page.get("status") == "completed":
                    page_index[normalized] = page

    pairs: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str | None]] = set()
    for source_page in pages:
        if source_page.get("status") != "completed":
            continue
        source_url = _page_url(source_page)
        if not source_url:
            continue
        for link in (source_page.get("signals") or {}).get("language_links") or []:
            if not isinstance(link, dict):
                continue
            target_url = _normalize_url(link.get("href"), source_url)
            if not target_url:
                continue
            target_page = page_index.get(target_url)
            language_hint, relation_basis, confidence = _language_hint(link)
            target_page_language = _page_language(target_page)
            target_language = target_page_language or language_hint
            dedupe_key = (source_url, target_url, target_language)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            if target_url == source_url:
                status = "self_reference"
            elif not target_page:
                status = "target_not_acquired"
            elif target_page.get("status") == "completed":
                status = "completed_pair"
            else:
                status = "target_acquisition_failed"
            pairs.append(
                {
                    "pair_id": _pair_id(source_url, target_url, target_language),
                    "source_url": source_url,
                    "target_url": target_url,
                    "source_language": _page_language(source_page),
                    "target_language": target_language,
                    "target_page_language": target_page_language,
                    "declared_target_language": language_hint,
                    "status": status,
                    "relation_basis": relation_basis,
                    "relation_confidence": confidence,
                    "reciprocal": False,
                    "link_evidence": {
                        key: link.get(key)
                        for key in (
                            "text",
                            "title",
                            "aria_label",
                            "hreflang",
                            "lang",
                            "rel",
                            "context",
                            "source",
                        )
                        if link.get(key) is not None
                    },
                }
            )

    directed_relations = {
        (pair["source_url"], pair["target_url"])
        for pair in pairs
        if pair["status"] != "self_reference"
    }
    for pair in pairs:
        pair["reciprocal"] = (pair["target_url"], pair["source_url"]) in directed_relations

    status_counts = Counter(str(pair["status"]) for pair in pairs)
    language_counts = Counter(
        str(pair["target_language"])
        for pair in pairs
        if pair.get("target_language")
    )
    completed_pairs = [pair for pair in pairs if pair["status"] == "completed_pair"]
    return {
        "schema_version": "1.0",
        "status": "collected" if pairs else "not_available",
        "pairs": pairs,
        "summary": {
            "page_record_count": len(pages),
            "indexed_url_count": len(page_index),
            "pair_count": len(pairs),
            "completed_pair_count": len(completed_pairs),
            "unresolved_pair_count": sum(
                count
                for status, count in status_counts.items()
                if status in {"target_not_acquired", "target_acquisition_failed"}
            ),
            "reciprocal_pair_count": sum(1 for pair in pairs if pair["reciprocal"]),
            "status_counts": dict(status_counts),
            "target_language_counts": dict(language_counts),
            "evidence_note": (
                "Pairs are derived from explicit public language-link evidence. "
                "This manifest does not judge translation quality, spelling, Unicode correctness or content parity."
            ),
        },
    }
