from __future__ import annotations

from dataclasses import dataclass
from ipaddress import ip_address
import socket
from typing import Callable
from urllib.parse import urlsplit

from app.core.enums import AuditMode, AuditStatus


OFFICIAL_GOVERNMENT_SUFFIXES = ("gov.in", "nic.in")
ELIGIBLE_INSTITUTION_SUFFIXES = ("edu.in", "res.in", "ac.in")
SAFE_PUBLIC_SCHEMES = ("http", "https")
DEFAULT_ALLOWED_PORTS = {80, 443}


@dataclass(frozen=True)
class UrlPolicyResult:
    url: str
    audit_mode: AuditMode
    fetch_allowed: bool
    domain_status: AuditStatus
    hostname: str | None
    reason: str
    is_https: bool
    is_official_government_domain: bool
    is_eligible_institution_domain: bool

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "audit_mode": self.audit_mode.value,
            "fetch_allowed": self.fetch_allowed,
            "domain_status": self.domain_status.value,
            "hostname": self.hostname,
            "reason": self.reason,
            "is_https": self.is_https,
            "is_official_government_domain": self.is_official_government_domain,
            "is_eligible_institution_domain": self.is_eligible_institution_domain,
        }


@dataclass(frozen=True)
class DnsPolicyResult:
    hostname: str
    audit_mode: AuditMode
    fetch_allowed: bool
    resolved_addresses: tuple[str, ...]
    reason: str

    def to_dict(self) -> dict:
        return {
            "hostname": self.hostname,
            "audit_mode": self.audit_mode.value,
            "fetch_allowed": self.fetch_allowed,
            "resolved_addresses": list(self.resolved_addresses),
            "reason": self.reason,
        }


DnsResolver = Callable[[str], list[str]]


def _hostname_matches(hostname: str, suffixes: tuple[str, ...]) -> bool:
    return any(hostname == suffix or hostname.endswith("." + suffix) for suffix in suffixes)


def _is_unsafe_public_ip(address: str) -> bool:
    ip = ip_address(address)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def _is_private_or_local_hostname(hostname: str) -> bool:
    if hostname in {"localhost", "localhost.localdomain"}:
        return True
    if hostname.endswith(".local"):
        return True
    try:
        _ip = ip_address(hostname)
    except ValueError:
        return False
    return _is_unsafe_public_ip(hostname)


def resolve_hostname_addresses(hostname: str) -> list[str]:
    try:
        records = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return []
    addresses: list[str] = []
    for record in records:
        socket_address = record[4]
        if not socket_address:
            continue
        address = socket_address[0]
        if address not in addresses:
            addresses.append(address)
    return addresses


def evaluate_dns_policy(
    hostname: str | None,
    audit_mode: AuditMode = AuditMode.READINESS,
    resolver: DnsResolver = resolve_hostname_addresses,
) -> DnsPolicyResult:
    normalized_hostname = (hostname or "").strip().lower()
    if not normalized_hostname:
        return DnsPolicyResult(
            hostname="",
            audit_mode=audit_mode,
            fetch_allowed=False,
            resolved_addresses=(),
            reason="The URL must include a hostname before DNS validation.",
        )

    if audit_mode == AuditMode.STAGING:
        return DnsPolicyResult(
            hostname=normalized_hostname,
            audit_mode=audit_mode,
            fetch_allowed=True,
            resolved_addresses=(),
            reason="DNS public-address validation is disabled in staging mode.",
        )

    try:
        literal_ip = ip_address(normalized_hostname)
    except ValueError:
        literal_ip = None
    if literal_ip:
        address = str(literal_ip)
        if _is_unsafe_public_ip(address):
            return DnsPolicyResult(
                hostname=normalized_hostname,
                audit_mode=audit_mode,
                fetch_allowed=False,
                resolved_addresses=(address,),
                reason="The hostname resolves to a private, local, reserved, or otherwise non-public IP address.",
            )
        return DnsPolicyResult(
            hostname=normalized_hostname,
            audit_mode=audit_mode,
            fetch_allowed=True,
            resolved_addresses=(address,),
            reason="The literal IP address is publicly routable.",
        )

    try:
        addresses = resolver(normalized_hostname)
    except OSError as error:
        return DnsPolicyResult(
            hostname=normalized_hostname,
            audit_mode=audit_mode,
            fetch_allowed=False,
            resolved_addresses=(),
            reason=(
                "DNS validation could not open a network socket. "
                f"The local operating system or firewall blocked the request: {error}"
            ),
        )
    if not addresses:
        return DnsPolicyResult(
            hostname=normalized_hostname,
            audit_mode=audit_mode,
            fetch_allowed=False,
            resolved_addresses=(),
            reason="The hostname could not be resolved by DNS.",
        )

    unsafe_addresses = [address for address in addresses if _is_unsafe_public_ip(address)]
    if unsafe_addresses:
        return DnsPolicyResult(
            hostname=normalized_hostname,
            audit_mode=audit_mode,
            fetch_allowed=False,
            resolved_addresses=tuple(addresses),
            reason="The hostname resolves to at least one private, local, reserved, or otherwise non-public IP address.",
        )

    return DnsPolicyResult(
        hostname=normalized_hostname,
        audit_mode=audit_mode,
        fetch_allowed=True,
        resolved_addresses=tuple(addresses),
        reason="The hostname resolves only to public routable IP addresses.",
    )


def evaluate_url_policy(url: str, audit_mode: AuditMode = AuditMode.READINESS) -> UrlPolicyResult:
    cleaned_url = url.strip()
    try:
        parsed_url = urlsplit(cleaned_url)
    except ValueError:
        return UrlPolicyResult(
            url=cleaned_url,
            audit_mode=audit_mode,
            fetch_allowed=False,
            domain_status=AuditStatus.ERROR,
            hostname=None,
            reason="The URL could not be parsed.",
            is_https=False,
            is_official_government_domain=False,
            is_eligible_institution_domain=False,
        )

    hostname = (parsed_url.hostname or "").lower()
    scheme = parsed_url.scheme.lower()
    is_https = scheme == "https"
    is_official = _hostname_matches(hostname, OFFICIAL_GOVERNMENT_SUFFIXES) if hostname else False
    is_institution = _hostname_matches(hostname, ELIGIBLE_INSTITUTION_SUFFIXES) if hostname else False

    if scheme not in SAFE_PUBLIC_SCHEMES:
        return UrlPolicyResult(
            url=cleaned_url,
            audit_mode=audit_mode,
            fetch_allowed=False,
            domain_status=AuditStatus.ERROR,
            hostname=hostname or None,
            reason="Only HTTP and HTTPS URLs can be audited.",
            is_https=is_https,
            is_official_government_domain=is_official,
            is_eligible_institution_domain=is_institution,
        )

    if not hostname:
        return UrlPolicyResult(
            url=cleaned_url,
            audit_mode=audit_mode,
            fetch_allowed=False,
            domain_status=AuditStatus.ERROR,
            hostname=None,
            reason="The URL must include a hostname.",
            is_https=is_https,
            is_official_government_domain=False,
            is_eligible_institution_domain=False,
        )

    if parsed_url.username or parsed_url.password:
        return UrlPolicyResult(
            url=cleaned_url,
            audit_mode=audit_mode,
            fetch_allowed=False,
            domain_status=AuditStatus.ERROR,
            hostname=hostname,
            reason="URLs with embedded credentials are not accepted.",
            is_https=is_https,
            is_official_government_domain=is_official,
            is_eligible_institution_domain=is_institution,
        )

    try:
        port = parsed_url.port
    except ValueError:
        port = -1

    if audit_mode != AuditMode.STAGING and port not in DEFAULT_ALLOWED_PORTS and port is not None:
        return UrlPolicyResult(
            url=cleaned_url,
            audit_mode=audit_mode,
            fetch_allowed=False,
            domain_status=AuditStatus.ERROR,
            hostname=hostname,
            reason="Only default HTTP/HTTPS ports are allowed in public audit modes.",
            is_https=is_https,
            is_official_government_domain=is_official,
            is_eligible_institution_domain=is_institution,
        )

    if audit_mode != AuditMode.STAGING and _is_private_or_local_hostname(hostname):
        return UrlPolicyResult(
            url=cleaned_url,
            audit_mode=audit_mode,
            fetch_allowed=False,
            domain_status=AuditStatus.ERROR,
            hostname=hostname,
            reason="Private, local, and reserved hosts are only allowed in staging mode.",
            is_https=is_https,
            is_official_government_domain=is_official,
            is_eligible_institution_domain=is_institution,
        )

    if is_official or is_institution:
        domain_status = AuditStatus.PASS
        reason = "Domain is eligible under the GIGW domain policy."
    elif audit_mode == AuditMode.OFFICIAL_PRE_AUDIT:
        domain_status = AuditStatus.FAIL
        reason = "Domain is fetchable, but not eligible for an official GIGW pre-audit."
    elif audit_mode == AuditMode.STAGING:
        domain_status = AuditStatus.MANUAL
        reason = "Domain is fetchable in staging mode; official eligibility is advisory."
    else:
        domain_status = AuditStatus.MANUAL
        reason = "Domain is fetchable for readiness checks; official eligibility is not assumed."

    return UrlPolicyResult(
        url=cleaned_url,
        audit_mode=audit_mode,
        fetch_allowed=True,
        domain_status=domain_status,
        hostname=hostname,
        reason=reason,
        is_https=is_https,
        is_official_government_domain=is_official,
        is_eligible_institution_domain=is_institution,
    )


def is_fetchable_audit_url(url: str, audit_mode: AuditMode = AuditMode.READINESS) -> bool:
    return evaluate_url_policy(url, audit_mode).fetch_allowed
