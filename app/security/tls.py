from __future__ import annotations

import hashlib
import socket
import ssl
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlsplit

from app.core.enums import AuditMode
from app.crawler.url_policy import DnsResolver, evaluate_dns_policy, evaluate_url_policy, resolve_hostname_addresses


TlsProbeRunner = Callable[[str, int, float], dict[str, Any]]


@dataclass(frozen=True)
class PassiveSecurityConfig:
    audit_mode: AuditMode = AuditMode.READINESS
    timeout_seconds: float = 10.0
    validate_public_dns: bool = True
    dns_resolver: DnsResolver = resolve_hostname_addresses

    def __post_init__(self) -> None:
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")


@dataclass(frozen=True)
class TlsProbeResult:
    status: str
    url: str
    hostname: str | None = None
    port: int | None = None
    tls_version: str | None = None
    cipher: dict[str, Any] | None = None
    certificate: dict[str, Any] | None = None
    error: str | None = None
    diagnostics: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "url": self.url,
            "hostname": self.hostname,
            "port": self.port,
            "tls_version": self.tls_version,
            "cipher": self.cipher,
            "certificate": self.certificate,
            "error": self.error,
            "diagnostics": self.diagnostics,
        }


def _name_tuple_to_dict(items: tuple | list | None) -> dict[str, str]:
    output: dict[str, str] = {}
    for group in items or []:
        for key, value in group:
            output[str(key)] = str(value)
    return output


def _subject_alt_names(cert: dict[str, Any]) -> list[str]:
    names = []
    for name_type, value in cert.get("subjectAltName") or []:
        if str(name_type).lower() == "dns":
            names.append(str(value))
    return sorted(set(names))


def _default_tls_runner(hostname: str, port: int, timeout_seconds: float) -> dict[str, Any]:
    context = ssl.create_default_context()
    with socket.create_connection((hostname, port), timeout=timeout_seconds) as raw_socket:
        with context.wrap_socket(raw_socket, server_hostname=hostname) as tls_socket:
            der_cert = tls_socket.getpeercert(binary_form=True)
            cert = tls_socket.getpeercert()
            cipher = tls_socket.cipher()
            return {
                "tls_version": tls_socket.version(),
                "cipher": {
                    "name": cipher[0] if cipher else None,
                    "protocol": cipher[1] if cipher else None,
                    "secret_bits": cipher[2] if cipher else None,
                },
                "certificate": {
                    "sha256": hashlib.sha256(der_cert).hexdigest() if der_cert else None,
                    "subject": _name_tuple_to_dict(cert.get("subject")),
                    "issuer": _name_tuple_to_dict(cert.get("issuer")),
                    "serial_number": cert.get("serialNumber"),
                    "not_before": cert.get("notBefore"),
                    "not_after": cert.get("notAfter"),
                    "subject_alt_names": _subject_alt_names(cert),
                },
            }


def collect_tls_metadata(
    url: str,
    config: PassiveSecurityConfig | None = None,
    runner: TlsProbeRunner | None = None,
) -> TlsProbeResult:
    config = config or PassiveSecurityConfig()
    cleaned_url = (url or "").strip()
    policy = evaluate_url_policy(cleaned_url, config.audit_mode)
    diagnostics: dict[str, Any] = {"url_policy": policy.to_dict()}
    if not policy.fetch_allowed:
        return TlsProbeResult(
            status="blocked",
            url=cleaned_url,
            hostname=policy.hostname,
            error=policy.reason,
            diagnostics=diagnostics,
        )

    parsed = urlsplit(cleaned_url)
    if parsed.scheme.lower() != "https":
        return TlsProbeResult(
            status="not_applicable",
            url=cleaned_url,
            hostname=policy.hostname,
            error="TLS metadata is only available for HTTPS URLs.",
            diagnostics=diagnostics,
        )

    hostname = policy.hostname
    if not hostname:
        return TlsProbeResult(
            status="blocked",
            url=cleaned_url,
            error="URL hostname could not be determined.",
            diagnostics=diagnostics,
        )
    if config.validate_public_dns:
        dns_policy = evaluate_dns_policy(hostname, config.audit_mode, config.dns_resolver)
        diagnostics["dns_policy"] = dns_policy.to_dict()
        if not dns_policy.fetch_allowed:
            return TlsProbeResult(
                status="blocked",
                url=cleaned_url,
                hostname=hostname,
                error=f"DNS safety check failed: {dns_policy.reason}",
                diagnostics=diagnostics,
            )

    port = parsed.port or 443
    active_runner = runner or _default_tls_runner
    try:
        result = active_runner(hostname, port, config.timeout_seconds)
    except TimeoutError as error:
        return TlsProbeResult(
            status="timeout",
            url=cleaned_url,
            hostname=hostname,
            port=port,
            error=str(error),
            diagnostics=diagnostics,
        )
    except OSError as error:
        return TlsProbeResult(
            status="failed",
            url=cleaned_url,
            hostname=hostname,
            port=port,
            error=str(error),
            diagnostics=diagnostics,
        )
    except ssl.SSLError as error:
        return TlsProbeResult(
            status="failed",
            url=cleaned_url,
            hostname=hostname,
            port=port,
            error=str(error),
            diagnostics=diagnostics,
        )

    return TlsProbeResult(
        status="completed",
        url=cleaned_url,
        hostname=hostname,
        port=port,
        tls_version=result.get("tls_version"),
        cipher=result.get("cipher"),
        certificate=result.get("certificate"),
        diagnostics=diagnostics,
    )
