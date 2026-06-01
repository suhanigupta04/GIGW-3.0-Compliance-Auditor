from urllib.parse import urlsplit


ALLOWED_DOMAIN_SUFFIXES = ("gov.in", "nic.in")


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