from __future__ import annotations
from urllib.parse import urljoin
import httpx
from app.core.enums import AuditMode
from app.crawler.evidence_extractor import extract_html_signals
from app.crawler.url_policy import evaluate_url_policy

MAX_REDIRECTS = 5
MAX_RESPONSE_BYTES = 2_000_000
SECURITY_HEADER_KEYS = {
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
}
BROWSER_COMPATIBLE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)
DEFAULT_ACCEPT_HEADER = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"


def _fetch_with_checked_redirects(url: str, audit_mode: AuditMode) -> httpx.Response:
    headers = {
        "User-Agent": BROWSER_COMPATIBLE_USER_AGENT,
        "Accept": DEFAULT_ACCEPT_HEADER,
        "Accept-Encoding": "identity",
        "Accept-Language": "en-US,en;q=0.9,hi;q=0.8",
    }
    current_url = url
    with httpx.Client(headers=headers, timeout=15.0, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            response = client.get(current_url)
            if 300 <= response.status_code < 400:
                redirect_location = response.headers.get("location")
                if not redirect_location:
                    raise ValueError("The website returned a redirect without a destination.")
                next_url = urljoin(current_url, redirect_location)
                redirect_policy = evaluate_url_policy(next_url, audit_mode)
                if not redirect_policy.fetch_allowed:
                    raise ValueError(f"Unsafe redirect blocked: {redirect_policy.reason}")
                current_url = next_url
                continue
            return response
    raise ValueError("The website exceeded the maximum redirect limit.")


def fetch_page(url: str, audit_mode: AuditMode = AuditMode.READINESS) -> dict:
    cleaned_url = url.strip()
    url_policy = evaluate_url_policy(cleaned_url, audit_mode)

    if not url_policy.fetch_allowed:
        return {
            "status": "failed",
            "error": url_policy.reason,
            "url_policy": url_policy.to_dict(),
        }

    try:
        response = _fetch_with_checked_redirects(cleaned_url, audit_mode)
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

    signals = extract_html_signals(response.text)

    return {
        "status": "completed",
        "requested_url": cleaned_url,
        "final_url": str(response.url),
        "http_status_code": response.status_code,
        "headers": {
            key.lower(): value
            for key, value in response.headers.items()
            if key.lower() in SECURITY_HEADER_KEYS
        },
        "is_https": str(response.url).startswith("https"),
        "content_type": content_type,
        "is_gov_in_domain": url_policy.is_official_government_domain,
        "is_eligible_gigw_domain": (
            url_policy.is_official_government_domain or url_policy.is_eligible_institution_domain
        ),
        "domain_policy_status": url_policy.domain_status.value,
        "audit_mode": audit_mode.value,
        "url_policy": url_policy.to_dict(),
        **signals,
    }


if __name__ == "__main__":
    import json
    result = fetch_page("https://www.india.gov.in/")
    print(json.dumps(result, indent=2))
