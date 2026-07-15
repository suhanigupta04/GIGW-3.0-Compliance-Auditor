from __future__ import annotations

import re
from datetime import datetime
from pathlib import PurePosixPath

from bs4 import BeautifulSoup


FILE_EXTENSIONS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".zip", ".csv", ".rtf", ".txt")
SOCIAL_HOST_KEYWORDS = ("facebook.", "twitter.", "x.com", "youtube.", "youtu.be", "instagram.", "linkedin.")
LANGUAGE_KEYWORDS = ("hindi", "english", "हिन्दी", "हिंदी", "language", "lang=")
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?(?:0\d{2,4}[\s-]?)?\d{6,8}")
FILE_SIZE_RE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:kb|mb|gb)\b", re.IGNORECASE)
MEDIA_EXTENSIONS = (".mp3", ".mp4", ".webm", ".wav", ".ogg", ".m4a", ".mov", ".avi")
GENERIC_LINK_TEXT = {"click here", "here", "read more", "more", "download", "view", "link"}
SOFT_404_PHRASES = (
    "page not found",
    "404 not found",
    "the page you requested could not be found",
    "requested page was not found",
    "sorry, we could not find",
)
LAST_UPDATED_DATE_RE = re.compile(
    r"\b(?P<label>last updated|last reviewed|updated on)\b"
    r"\s*(?::|-|on)?\s*"
    r"(?P<date>"
    r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4}"
    r"|[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{4}[./-]\d{1,2}[./-]\d{1,2}"
    r"|\d{1,2}[./-]\d{1,2}[./-]\d{4}"
    r")",
    re.IGNORECASE,
)
LAST_UPDATED_DATE_FORMATS = (
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%B %d %Y",
    "%b %d, %Y",
    "%b %d %Y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%d.%m.%Y",
)


def _clean_text(value: str | None) -> str:
    return " ".join((value or "").split())


def _image_alt_texts(anchor) -> list[str]:
    return [
        _clean_text(image.get("alt"))
        for image in anchor.find_all("img")
        if _clean_text(image.get("alt"))
    ]


def _link_accessible_name(link: dict) -> str:
    return _clean_text(
        " ".join(
            str(value or "")
            for value in (
                link.get("aria_label"),
                link.get("text"),
                link.get("title"),
                " ".join(link.get("image_alt_texts") or []),
            )
        )
    )


def _extract_last_updated_dates(page_text: str) -> list[dict]:
    dates: list[dict] = []
    for match in LAST_UPDATED_DATE_RE.finditer(page_text):
        raw_date = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", match.group("date"), flags=re.I)
        normalized: str | None = None
        for date_format in LAST_UPDATED_DATE_FORMATS:
            try:
                normalized = datetime.strptime(raw_date, date_format).date().isoformat()
                break
            except ValueError:
                continue
        if normalized:
            dates.append(
                {
                    "label": match.group("label").lower(),
                    "raw_date": match.group("date"),
                    "normalized_date": normalized,
                    "matched_text": match.group(0),
                }
            )
    return dates


def _nearby_text(tag, limit: int = 400) -> str:
    parent = tag.find_parent(["li", "p", "tr", "td", "div", "section", "article"]) if tag else None
    context = parent.get_text(" ", strip=True) if parent else tag.get_text(" ", strip=True)
    return _clean_text(context)[:limit]


def _media_stems(tag) -> set[str]:
    stems: set[str] = set()
    for value in [tag.get("src"), tag.get("poster")]:
        if value:
            stems.add(PurePosixPath(str(value).split("?", 1)[0]).stem.lower())
    for source in tag.find_all("source"):
        src = source.get("src")
        if src:
            stems.add(PurePosixPath(str(src).split("?", 1)[0]).stem.lower())
    return {stem for stem in stems if stem}


def _has_nearby_transcript(tag) -> bool:
    if not tag:
        return False
    stems = _media_stems(tag)
    contexts = [_nearby_text(tag, limit=800)]
    for sibling in list(tag.find_next_siblings(limit=3)) + list(tag.find_previous_siblings(limit=3)):
        contexts.append(_clean_text(sibling.get_text(" ", strip=True))[:400])
        for link in sibling.find_all("a", href=True):
            link_context = f"{link.get('href')} {link.get_text(' ', strip=True)}".lower()
            if "transcript" in link_context and (not stems or any(stem in link_context for stem in stems)):
                return True
    return any("transcript" in context.lower() and any(stem in context.lower() for stem in stems) for context in contexts)


def _link_haystack(link: dict) -> str:
    return " ".join(
        str(value or "").lower()
        for value in (
            link.get("href"),
            link.get("text"),
            link.get("title"),
            link.get("aria_label"),
            link.get("context"),
        )
    )


def _extract_emails(page_text: str, links: list[dict]) -> list[str]:
    emails = set(EMAIL_RE.findall(page_text))
    for link in links:
        href = str(link.get("href") or "")
        if href.lower().startswith("mailto:"):
            emails.add(href.split(":", 1)[1].split("?", 1)[0])
    return sorted(email for email in emails if email)


def _extract_phone_numbers(page_text: str) -> list[str]:
    numbers = {_clean_text(match.group(0)) for match in PHONE_RE.finditer(page_text)}
    return sorted(number for number in numbers if len(re.sub(r"\D", "", number)) >= 8)


def _file_extension(href: str | None) -> str:
    clean_href = (href or "").lower().split("?", 1)[0].split("#", 1)[0]
    if "." not in clean_href.rsplit("/", 1)[-1]:
        return ""
    extension = clean_href.rsplit(".", 1)[-1]
    return extension if f".{extension}" in FILE_EXTENSIONS else ""


def _is_media_url(value: str | None) -> bool:
    cleaned = (value or "").lower().split("?", 1)[0].split("#", 1)[0]
    return any(cleaned.endswith(extension) for extension in MEDIA_EXTENSIONS)


def _has_label_for_control(soup: BeautifulSoup, control) -> bool:
    control_id = control.get("id")
    if control_id and soup.find("label", attrs={"for": control_id}):
        return True
    if control.find_parent("label"):
        return True
    if control.get("aria-label") or control.get("aria-labelledby") or control.get("title"):
        return True
    return False


def _heading_structure(headings: list[dict]) -> dict:
    skips: list[dict] = []
    previous_level: int | None = None
    for heading in headings:
        level = int(heading["level"])
        if previous_level is not None and level > previous_level + 1:
            skips.append(
                {
                    "from_level": previous_level,
                    "to_level": level,
                    "text": heading.get("text"),
                }
            )
        previous_level = level
    return {
        "h1_count": sum(1 for heading in headings if heading["level"] == 1),
        "level_skips": skips,
        "level_skip_count": len(skips),
    }


def _extract_tables(soup: BeautifulSoup) -> list[dict]:
    tables: list[dict] = []
    for table in soup.find_all("table"):
        headers = table.find_all("th")
        tables.append(
            {
                "caption": _clean_text(table.caption.get_text(" ", strip=True)) if table.caption else None,
                "row_count": len(table.find_all("tr")),
                "header_cell_count": len(headers),
                "headers_with_scope_count": sum(1 for header in headers if header.get("scope")),
                "has_headers_attribute": bool(table.find(attrs={"headers": True})),
                "role": table.get("role"),
                "likely_layout_table": table.get("role") in {"presentation", "none"} or not headers,
            }
        )
    return tables


def _extract_iframes(soup: BeautifulSoup) -> list[dict]:
    return [
        {
            "src": iframe.get("src"),
            "title": iframe.get("title"),
            "aria_label": iframe.get("aria-label"),
            "aria_labelledby": iframe.get("aria-labelledby"),
            "has_accessible_name": bool(
                iframe.get("title") or iframe.get("aria-label") or iframe.get("aria-labelledby")
            ),
        }
        for iframe in soup.find_all("iframe")
    ]


def _extract_svg_images(soup: BeautifulSoup) -> list[dict]:
    return [
        {
            "role": svg.get("role"),
            "aria_label": svg.get("aria-label"),
            "aria_labelledby": svg.get("aria-labelledby"),
            "title": _clean_text(svg.find("title").get_text(" ", strip=True)) if svg.find("title") else None,
            "description": _clean_text(svg.find("desc").get_text(" ", strip=True)) if svg.find("desc") else None,
        }
        for svg in soup.find_all("svg")
    ]


def extract_html_signals(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    meta_tags = {}
    for tag in soup.find_all("meta"):
        name = tag.get("name") or tag.get("property") or tag.get("http-equiv")
        content = tag.get("content")
        if name and content:
            meta_tags[name.lower()] = content

    all_anchor_tags = soup.find_all("a", href=True)
    all_links_lower = [a.get("href", "").lower() for a in all_anchor_tags]
    all_link_texts = [a.get_text(strip=True).lower() for a in all_anchor_tags]
    all_images = [
        {
            "src": img.get("src"),
            "alt": img.get("alt"),
            "title": img.get("title"),
            "width": img.get("width"),
            "height": img.get("height"),
            "loading": img.get("loading"),
        }
        for img in soup.find_all("img")
    ]
    media_elements = []
    for media in soup.find_all(["audio", "video"]):
        sources = [
            {
                "src": source.get("src"),
                "type": source.get("type"),
            }
            for source in media.find_all("source")
            if source.get("src")
        ]
        tracks = [
            {
                "src": track.get("src"),
                "kind": track.get("kind"),
                "srclang": track.get("srclang"),
                "label": track.get("label"),
                "default": track.has_attr("default"),
            }
            for track in media.find_all("track")
            if track.get("src") or track.get("kind")
        ]
        media_elements.append(
            {
                "tag": media.name,
                "src": media.get("src"),
                "controls": media.has_attr("controls"),
                "autoplay": media.has_attr("autoplay"),
                "muted": media.has_attr("muted"),
                "loop": media.has_attr("loop"),
                "poster": media.get("poster"),
                "sources": sources,
                "tracks": tracks,
                "has_captions": any(str(track.get("kind") or "").lower() in {"captions", "subtitles"} for track in tracks),
                "has_transcript_link_nearby": _has_nearby_transcript(media),
                "context": _nearby_text(media),
            }
        )
    links = [
        {
            "href": a.get("href"),
            "text": _clean_text(a.get_text(" ", strip=True)),
            "title": a.get("title"),
            "aria_label": a.get("aria-label"),
            "hreflang": a.get("hreflang"),
            "lang": a.get("lang"),
            "rel": list(a.get("rel") or []),
            "target": a.get("target"),
            "image_alt_texts": _image_alt_texts(a),
            "context": _nearby_text(a),
        }
        for a in all_anchor_tags
    ]
    generic_links = [
        link
        for link in links
        if _clean_text(link.get("text")).lower() in GENERIC_LINK_TEXT
        and not link.get("aria_label")
        and not link.get("title")
    ]
    unnamed_links = [
        link
        for link in links
        if str(link.get("href") or "").strip()
        and not str(link.get("href") or "").strip().startswith("#")
        and not _link_accessible_name(link)
    ]
    new_tab_links = [link for link in links if str(link.get("target") or "").lower() == "_blank"]
    new_tab_links_without_warning = [
        link
        for link in new_tab_links
        if not any(
            warning in _link_haystack(link)
            for warning in ("new window", "new tab", "opens in", "external")
        )
    ]
    link_haystacks = [_link_haystack(link) for link in links]
    headings = [
        {
            "level": int(heading.name[1]),
            "text": _clean_text(heading.get_text(" ", strip=True)),
        }
        for heading in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
    ]
    heading_structure = _heading_structure(headings)
    forms = []
    for form in soup.find_all("form"):
        controls = form.find_all(["input", "select", "textarea"])
        controls_requiring_label = [
            control
            for control in controls
            if control.name != "input"
            or (control.get("type") or "text").lower()
            not in {"hidden", "submit", "button", "reset", "image"}
        ]
        forms.append(
            {
                "action": form.get("action"),
                "method": (form.get("method") or "get").lower(),
                "role": form.get("role"),
                "input_count": len(controls),
                "controls_missing_labels": sum(
                    1 for control in controls_requiring_label if not _has_label_for_control(soup, control)
                ),
                "fieldset_count": len(form.find_all("fieldset")),
                "fieldset_without_legend_count": sum(
                    1 for fieldset in form.find_all("fieldset") if not fieldset.find("legend")
                ),
                "required_control_count": sum(
                    1
                    for control in controls
                    if control.has_attr("required") or control.get("aria-required") == "true"
                ),
                "invalid_control_count": sum(
                    1 for control in controls if control.get("aria-invalid") == "true"
                ),
                "described_control_count": sum(
                    1 for control in controls if control.get("aria-describedby")
                ),
            }
        )
    file_links = []
    media_links = []
    for link in links:
        extension = _file_extension(link.get("href"))
        if not extension:
            if _is_media_url(link.get("href")):
                media_links.append(
                    {
                        "url": link.get("href"),
                        "link_text": link.get("text"),
                        "title": link.get("title"),
                        "context": link.get("context"),
                    }
                )
            continue
        context = link.get("context") or ""
        file_links.append(
            {
                **link,
                "extension": extension,
                "format_hint": extension.upper(),
                "size_text": next(iter(FILE_SIZE_RE.findall(context)), None),
                "usage_instruction_present": any(
                    phrase in context.lower()
                    for phrase in ("download", "open", "view", "install", "requires", "reader")
                ),
            }
        )
    landmark_roles = [
        tag.get("role")
        for tag in soup.find_all(attrs={"role": True})
        if tag.get("role")
    ]
    semantic_landmark_counts = {
        name: len(soup.find_all(name))
        for name in ("header", "nav", "main", "footer", "aside")
    }
    aria_role_counts: dict[str, int] = {}
    for role in landmark_roles:
        normalized_role = str(role).strip().lower()
        aria_role_counts[normalized_role] = aria_role_counts.get(normalized_role, 0) + 1
    tables = _extract_tables(soup)
    iframes = _extract_iframes(soup)
    svg_images = _extract_svg_images(soup)
    element_ids = [
        str(tag.get("id")).strip()
        for tag in soup.find_all(attrs={"id": True})
        if str(tag.get("id") or "").strip()
    ]
    duplicate_ids = sorted({element_id for element_id in element_ids if element_ids.count(element_id) > 1})
    header = soup.find("header")
    footer = soup.find("footer")
    main = soup.find("main")
    nav = soup.find("nav")
    page_text = soup.get_text(" ", strip=True)
    page_text_lower = html.lower()
    visible_text_lower = page_text.lower()
    emails = _extract_emails(page_text, links)
    phone_numbers = _extract_phone_numbers(page_text)
    social_links = [
        link
        for link in links
        if any(keyword in str(link.get("href") or "").lower() for keyword in SOCIAL_HOST_KEYWORDS)
    ]
    language_links = [
        link
        for link in links
        if link.get("hreflang")
        or link.get("lang")
        or any(keyword in _link_haystack(link) for keyword in LANGUAGE_KEYWORDS)
    ]
    alternate_language_links = [
        {
            "href": alternate.get("href"),
            "text": None,
            "title": alternate.get("title"),
            "aria_label": None,
            "hreflang": alternate.get("hreflang"),
            "lang": alternate.get("lang"),
            "rel": list(alternate.get("rel") or []),
            "target": None,
            "context": "document-head alternate language declaration",
            "source": "link_alternate",
        }
        for alternate in soup.find_all("link", href=True, hreflang=True)
        if "alternate" in [str(rel).lower() for rel in (alternate.get("rel") or [])]
    ]
    known_language_targets = {
        (str(link.get("href") or ""), str(link.get("hreflang") or ""))
        for link in language_links
    }
    language_links.extend(
        link
        for link in alternate_language_links
        if (str(link.get("href") or ""), str(link.get("hreflang") or ""))
        not in known_language_targets
    )
    policy_links = [
        link
        for link in links
        if any(keyword in _link_haystack(link) for keyword in ("privacy", "terms", "condition", "copyright", "accessibility", "grievance"))
    ]

    emblem_present = any(
        "emblem" in (img.get("src") or "").lower()
        or "emblem" in (img.get("alt") or "").lower()
        for img in soup.find_all("img")
    )
    skip_nav_present = any("skip" in text for text in all_link_texts[:5])
    hindi_present = any("\u0900" <= char <= "\u097f" for char in page_text)
    last_updated_present = any(
        phrase in page_text_lower
        for phrase in ["last updated", "last reviewed", "updated on"]
    )
    last_updated_dates = _extract_last_updated_dates(page_text)
    skip_navigation_links = [
        {
            **link,
            "position": index + 1,
            "target_id": str(link.get("href") or "")[1:] if str(link.get("href") or "").startswith("#") else None,
            "target_exists": bool(
                str(link.get("href") or "").startswith("#")
                and soup.find(id=str(link.get("href"))[1:])
            ),
        }
        for index, link in enumerate(links[:10])
        if "skip" in _clean_text(link.get("text")).lower()
    ]
    canonical_tag = soup.find("link", rel=lambda value: value and "canonical" in value)
    json_ld_tags = [
        tag.get_text(strip=True)
        for tag in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)})
        if tag.get_text(strip=True)
    ]
    open_graph_tags = {
        key: value
        for key, value in meta_tags.items()
        if key.startswith("og:")
    }
    soft_404_indicators = [phrase for phrase in SOFT_404_PHRASES if phrase in visible_text_lower]

    return {
        "has_national_emblem": emblem_present,
        "has_india_gov_reference": "india.gov.in" in page_text_lower,
        "title": soup.title.get_text(strip=True) if soup.title else None,
        "language": soup.html.get("lang") if soup.html else None,
        "meta_description": meta_tags.get("description"),
        "meta_keywords": meta_tags.get("keywords"),
        "h1_tags": [h.get_text(" ", strip=True) for h in soup.find_all("h1")],
        "heading_count": len(headings),
        "headings": headings,
        "heading_structure": heading_structure,
        "has_header": header is not None,
        "has_footer": footer is not None,
        "has_nav": nav is not None,
        "has_main_landmark": main is not None or "main" in landmark_roles,
        "header_text_sample": _clean_text(header.get_text(" ", strip=True))[:500] if header else None,
        "footer_text_sample": _clean_text(footer.get_text(" ", strip=True))[:500] if footer else None,
        "has_last_updated": last_updated_present,
        "has_last_updated_date": bool(last_updated_dates),
        "last_updated_date_count": len(last_updated_dates),
        "last_updated_dates": last_updated_dates[:20],
        "hindi_content_present": hindi_present,
        "has_skip_navigation": skip_nav_present,
        "skip_navigation_links": skip_navigation_links,
        "skip_navigation_target_valid": any(link.get("target_exists") for link in skip_navigation_links),
        "has_contact_link": any("contact" in link for link in link_haystacks),
        "has_about_link": any("about" in link for link in link_haystacks),
        "has_help_link": any("help" in link for link in link_haystacks),
        "has_feedback_link": any("feedback" in link for link in link_haystacks),
        "has_sitemap_link": any(
            "sitemap" in link or "site-map" in link or "site map" in link for link in link_haystacks
        ),
        "has_search": bool(
            soup.find("input", {"type": "search"})
            or soup.find("form", attrs={"role": "search"})
            or any("search" in link for link in link_haystacks)
        ),
        "image_count": len(all_images),
        "images_missing_alt": sum(1 for image in all_images if image["alt"] is None),
        "images_empty_alt": sum(1 for image in all_images if image["alt"] == ""),
        "form_count": len(forms),
        "forms": forms,
        "form_controls_missing_labels": sum(form["controls_missing_labels"] for form in forms),
        "contact_emails": emails[:50],
        "contact_phone_numbers": phone_numbers[:50],
        "email_count": len(emails),
        "phone_number_count": len(phone_numbers),
        "link_count": len(all_links_lower),
        "all_links": [a.get("href") for a in all_anchor_tags][:50],
        "links": links,
        "generic_link_count": len(generic_links),
        "generic_links": generic_links[:100],
        "unnamed_link_count": len(unnamed_links),
        "unnamed_links": unnamed_links[:100],
        "new_tab_link_count": len(new_tab_links),
        "new_tab_without_warning_count": len(new_tab_links_without_warning),
        "new_tab_links_without_warning": new_tab_links_without_warning[:100],
        "file_links": file_links,
        "document_link_count": len(file_links),
        "media_elements": media_elements[:100],
        "media_element_count": len(media_elements),
        "media_links": media_links[:100],
        "media_link_count": len(media_links),
        "media_without_captions_count": sum(
            1
            for media in media_elements
            if media.get("tag") == "video" and not media.get("has_captions")
        ),
        "media_without_transcript_count": sum(
            1
            for media in media_elements
            if media.get("tag") in {"audio", "video"} and not media.get("has_transcript_link_nearby")
        ),
        "social_links": social_links[:50],
        "social_link_count": len(social_links),
        "language_links": language_links[:50],
        "language_link_count": len(language_links),
        "policy_links": policy_links[:50],
        "policy_link_count": len(policy_links),
        "external_resource_counts": {
            "scripts": len(soup.find_all("script")),
            "stylesheets": len(soup.find_all("link", rel=lambda value: value and "stylesheet" in value)),
        },
        "landmark_roles": landmark_roles,
        "semantic_landmark_counts": semantic_landmark_counts,
        "aria_role_counts": aria_role_counts,
        "duplicate_aria_landmark_roles": sorted(
            role for role, count in aria_role_counts.items() if count > 1 and role in {"banner", "main", "contentinfo"}
        ),
        "tables": tables[:100],
        "table_count": len(tables),
        "data_tables_missing_caption_count": sum(
            1 for table in tables if not table.get("likely_layout_table") and not table.get("caption")
        ),
        "data_table_headers_missing_scope_count": sum(
            max(int(table.get("header_cell_count") or 0) - int(table.get("headers_with_scope_count") or 0), 0)
            for table in tables
            if not table.get("likely_layout_table")
        ),
        "iframes": iframes[:100],
        "iframe_count": len(iframes),
        "iframes_missing_accessible_name_count": sum(1 for iframe in iframes if not iframe["has_accessible_name"]),
        "svg_images": svg_images[:100],
        "svg_count": len(svg_images),
        "svg_missing_accessible_text_count": sum(
            1
            for svg in svg_images
            if not (svg.get("title") or svg.get("description") or svg.get("aria_label") or svg.get("aria_labelledby"))
        ),
        "element_id_count": len(element_ids),
        "duplicate_id_count": len(duplicate_ids),
        "duplicate_ids": duplicate_ids[:100],
        "canonical_url": canonical_tag.get("href") if canonical_tag else None,
        "open_graph_tags": open_graph_tags,
        "open_graph_tag_count": len(open_graph_tags),
        "schema_org_json_ld_count": len(json_ld_tags),
        "schema_org_json_ld_samples": json_ld_tags[:10],
        "has_privacy_policy_link": any("privacy" in link for link in all_links_lower),
        "has_terms_link": any("terms" in link or "condition" in link for link in all_links_lower),
        "has_accessibility_statement_link": any("accessibility" in link for link in all_links_lower),
        "has_grievance_link": any("grievance" in link for link in all_links_lower),
        "visible_text_sample": page_text[:2000],
        "word_count": len(page_text.split()),
        "under_construction_indicators": [
            phrase
            for phrase in ["under construction", "coming soon", "work in progress"]
            if phrase in visible_text_lower
        ],
        "soft_404_indicators": soft_404_indicators,
        "soft_404_suspected": bool(soft_404_indicators),
        "all_images": all_images,
        "meta_tags": meta_tags,
    }
