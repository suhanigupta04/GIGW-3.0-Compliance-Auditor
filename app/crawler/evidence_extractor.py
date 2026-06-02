from __future__ import annotations

from bs4 import BeautifulSoup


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
    all_images = [{"src": img.get("src"), "alt": img.get("alt")} for img in soup.find_all("img")]
    page_text = soup.get_text(" ", strip=True)
    page_text_lower = html.lower()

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

    return {
        "has_national_emblem": emblem_present,
        "has_india_gov_reference": "india.gov.in" in page_text_lower,
        "title": soup.title.get_text(strip=True) if soup.title else None,
        "language": soup.html.get("lang") if soup.html else None,
        "meta_description": meta_tags.get("description"),
        "meta_keywords": meta_tags.get("keywords"),
        "h1_tags": [h.get_text(" ", strip=True) for h in soup.find_all("h1")],
        "heading_count": len(soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])),
        "has_last_updated": last_updated_present,
        "hindi_content_present": hindi_present,
        "has_skip_navigation": skip_nav_present,
        "has_contact_link": any("contact" in link for link in all_links_lower),
        "has_about_link": any("about" in link for link in all_links_lower),
        "has_help_link": any("help" in link for link in all_links_lower),
        "has_feedback_link": any("feedback" in link for link in all_links_lower),
        "has_sitemap_link": any(
            "sitemap" in link or "site-map" in link for link in all_links_lower
        ),
        "has_search": bool(
            soup.find("input", {"type": "search"})
            or soup.find("form", attrs={"role": "search"})
            or any("search" in link for link in all_links_lower)
        ),
        "image_count": len(all_images),
        "images_missing_alt": sum(1 for image in all_images if image["alt"] is None),
        "images_empty_alt": sum(1 for image in all_images if image["alt"] == ""),
        "form_count": len(soup.find_all("form")),
        "link_count": len(all_links_lower),
        "all_links": [a.get("href") for a in all_anchor_tags][:50],
        "all_images": all_images,
        "meta_tags": meta_tags,
    }

