from urllib.parse import urlsplit

from app.crawler.url_policy import (
    ELIGIBLE_INSTITUTION_SUFFIXES,
    OFFICIAL_GOVERNMENT_SUFFIXES,
    is_fetchable_audit_url,
)


ALLOWED_DOMAIN_SUFFIXES = OFFICIAL_GOVERNMENT_SUFFIXES


def is_allowed_government_url(url: str) -> bool:
    """
    Accept only secure .gov.in and .nic.in website URLs.
    """

    try:
        parsed_url = urlsplit(url.strip())
        hostname = (parsed_url.hostname or "").lower()

        if parsed_url.scheme.lower() != "https":
            return False

        if not hostname:
            return False

        if parsed_url.username or parsed_url.password:
            return False

        try:
            port = parsed_url.port
        except ValueError:
            return False

        if port not in (None, 443):
            return False

        return any(
            hostname == suffix or hostname.endswith("." + suffix)
            for suffix in ALLOWED_DOMAIN_SUFFIXES
        )

    except ValueError:
        return False


def is_eligible_gigw_domain(url: str) -> bool:
    try:
        parsed_url = urlsplit(url.strip())
        hostname = (parsed_url.hostname or "").lower()
        return any(
            hostname == suffix or hostname.endswith("." + suffix)
            for suffix in OFFICIAL_GOVERNMENT_SUFFIXES + ELIGIBLE_INSTITUTION_SUFFIXES
        )
    except ValueError:
        return False


__all__ = [
    "is_allowed_government_url",
    "is_eligible_gigw_domain",
    "is_fetchable_audit_url",
]
