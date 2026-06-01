from __future__ import annotations
from urllib.parse import urljoin
import httpx
from bs4 import BeautifulSoup
from app.crawler.url_validator import is_allowed_government_url

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 2_000_000


def _fetch_with_checked_redirects(url: str) -> httpx.Response:
    headers = {"User-Agent": "GIGW-AuditAI/0.1 (NIC Internship pre-audit tool)"}
    current_url = url
    with httpx.Client(headers=headers, timeout=15.0, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            response = client.get(current_url)
            if 300 <= response.status_code < 400:
                redirect_location = response.headers.get("location")
                if not redirect_location:
                    raise ValueError("The website returned a redirect without a destination.")
                next_url = urljoin(current_url, redirect_location)
                if not is_allowed_government_url(next_url):
                    raise ValueError("The website redirected outside the permitted .gov.in or .nic.in scope.")
                current_url = next_url
                continue
            return response
    raise ValueError("The website exceeded the maximum redirect limit.")


def fetch_page(url: str) -> dict:
    cleaned_url = url.strip()

    if not is_allowed_government_url(cleaned_url):
        return {
            "status": "failed",
            "error": "Enter a valid HTTPS .gov.in or .nic.in URL. Example: https://www.india.gov.in/",
        }

    try:
        response = _fetch_with_checked_redirects(cleaned_url)
    except httpx.TimeoutException:
        return {"status": "failed", "error": "The website did not respond within 15 seconds."}
    except httpx.HTTPError as error:
        return {"status": "failed", "error": f"Unable to fetch the website: {error}"}
    except ValueError as error:
        return {"status": "failed", "error": str(error)}

    content_type = response.headers.get("content-type", "").lower()

    if "text/html" not in content_type:
        return {"status": "failed", "error": "The URL did not return an HTML webpage.", "content_type": content_type}

    if len(response.content) > MAX_RESPONSE_BYTES:
        return {"status": "failed", "error": "The webpage response exceeded the 2 MB safety limit."}

    soup = BeautifulSoup(response.text, "html.parser")

    # Meta tags
    meta_tags = {}
    for tag in soup.find_all("meta"):
        name = tag.get("name") or tag.get("property") or tag.get("http-equiv")
        content = tag.get("content")
        if name and content:
            meta_tags[name.lower()] = content

    # Links
    all_anchor_tags = soup.find_all("a", href=True)
    all_links = [a.get("href", "").lower() for a in all_anchor_tags]
    all_link_texts = [a.get_text(strip=True).lower() for a in all_anchor_tags]

    # Images
    all_images = [{"src": img.get("src"), "alt": img.get("alt")} for img in soup.find_all("img")]

    # National emblem detection
    emblem_present = any(
        "emblem" in (img.get("src") or "").lower() or
        "emblem" in (img.get("alt") or "").lower()
        for img in soup.find_all("img")
    )

    # Skip navigation detection
    skip_nav_present = any("skip" in text for text in all_link_texts[:5])

    # Hindi detection
    hindi_present = any("\u0900" <= char <= "\u097f" for char in soup.get_text())

    # Last updated detection
    page_text_lower = response.text.lower()
    last_updated_present = any(
        phrase in page_text_lower
        for phrase in ["last updated", "last reviewed", "updated on"]
    )

    return {
        "status": "completed",
        "requested_url": cleaned_url,
        "final_url": str(response.url),
        "http_status_code": response.status_code,
        "is_https": str(response.url).startswith("https"),
        "content_type": content_type,
        "is_gov_in_domain": ".gov.in" in str(response.url) or ".nic.in" in str(response.url),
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
        "has_contact_link": any("contact" in l for l in all_links),
        "has_about_link": any("about" in l for l in all_links),
        "has_help_link": any("help" in l for l in all_links),
        "has_feedback_link": any("feedback" in l for l in all_links),
        "has_sitemap_link": any("sitemap" in l or "site-map" in l for l in all_links),
        "has_search": bool(
            soup.find("input", {"type": "search"}) or
            soup.find("form", attrs={"role": "search"}) or
            any("search" in l for l in all_links)
        ),
        "image_count": len(all_images),
        "images_missing_alt": sum(1 for img in all_images if img["alt"] is None),
        "images_empty_alt": sum(1 for img in all_images if img["alt"] == ""),
        "form_count": len(soup.find_all("form")),
        "link_count": len(all_links),
        "all_links": [a.get("href") for a in all_anchor_tags][:50],
        "all_images": all_images,
        "meta_tags": meta_tags,
    }


if __name__ == "__main__":
    import json
    result = fetch_page("https://www.india.gov.in/")
    print(json.dumps(result, indent=2))