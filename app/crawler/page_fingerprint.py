from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Any
from urllib.parse import urlsplit


def _normalize_text(value: Any, limit: int = 1000) -> str:
    text = " ".join(str(value or "").lower().split())
    return text[:limit]


def _bucket(value: Any, size: int) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        number = 0
    return (number // size) * size


def _hash_parts(*parts: object) -> str:
    raw = "|".join(str(part) for part in parts)
    return sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class PageFingerprint:
    content_fingerprint: str
    template_fingerprint: str
    canonical_path: str
    fingerprint_basis: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "content_fingerprint": self.content_fingerprint,
            "template_fingerprint": self.template_fingerprint,
            "canonical_path": self.canonical_path,
            "fingerprint_basis": self.fingerprint_basis,
        }


def fingerprint_page(url: str, signals: dict[str, Any]) -> PageFingerprint:
    parsed = urlsplit(url)
    canonical_path = parsed.path or "/"
    title = _normalize_text(signals.get("title"), 200)
    h1 = _normalize_text(" ".join(signals.get("h1_tags") or []), 300)
    text_sample = _normalize_text(signals.get("visible_text_sample"), 1000)
    heading_levels = ",".join(
        str(heading.get("level"))
        for heading in signals.get("headings") or []
        if heading.get("level") is not None
    )
    link_bucket = _bucket(signals.get("link_count"), 10)
    image_bucket = _bucket(signals.get("image_count"), 5)
    form_bucket = _bucket(signals.get("form_count"), 2)
    word_bucket = _bucket(signals.get("word_count"), 100)
    has_search = bool(signals.get("has_search"))
    has_skip = bool(signals.get("has_skip_navigation"))

    content_fingerprint = _hash_parts(
        title,
        h1,
        text_sample,
        word_bucket,
    )
    template_fingerprint = _hash_parts(
        heading_levels,
        link_bucket,
        image_bucket,
        form_bucket,
        has_search,
        has_skip,
        tuple(sorted(signals.get("landmark_roles") or [])),
    )
    return PageFingerprint(
        content_fingerprint=content_fingerprint,
        template_fingerprint=template_fingerprint,
        canonical_path=canonical_path,
        fingerprint_basis={
            "title": title,
            "h1": h1,
            "word_count_bucket": word_bucket,
            "link_count_bucket": link_bucket,
            "image_count_bucket": image_bucket,
            "form_count_bucket": form_bucket,
            "heading_levels": heading_levels,
            "has_search": has_search,
            "has_skip_navigation": has_skip,
        },
    )
