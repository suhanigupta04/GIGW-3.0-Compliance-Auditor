from __future__ import annotations

from dataclasses import dataclass

from app.core.enums import AuditMode
from app.crawler.url_policy import evaluate_url_policy


MAX_AUDIT_URL_LENGTH = 2048


@dataclass(frozen=True)
class AuditRequestValidation:
    raw_url: str
    normalized_url: str
    audit_mode: str
    valid: bool
    error: str | None
    url_policy: dict | None

    def to_dict(self) -> dict:
        return {
            "raw_url": self.raw_url,
            "normalized_url": self.normalized_url,
            "audit_mode": self.audit_mode,
            "valid": self.valid,
            "error": self.error,
            "url_policy": self.url_policy,
        }


def _has_control_or_whitespace(value: str) -> bool:
    return any(char.isspace() or ord(char) < 32 for char in value)


def validate_audit_request(raw_url: str, audit_mode: AuditMode = AuditMode.READINESS) -> AuditRequestValidation:
    """Validate user input before the crawler or browser layer sees it."""

    original_url = raw_url
    normalized_url = (raw_url or "").strip()
    if not normalized_url:
        return AuditRequestValidation(
            raw_url=original_url,
            normalized_url="",
            audit_mode=audit_mode.value,
            valid=False,
            error="Enter a URL to audit.",
            url_policy=None,
        )
    if len(normalized_url) > MAX_AUDIT_URL_LENGTH:
        return AuditRequestValidation(
            raw_url=original_url,
            normalized_url=normalized_url,
            audit_mode=audit_mode.value,
            valid=False,
            error=f"URL is too long. Maximum supported length is {MAX_AUDIT_URL_LENGTH} characters.",
            url_policy=None,
        )
    if _has_control_or_whitespace(normalized_url):
        return AuditRequestValidation(
            raw_url=original_url,
            normalized_url=normalized_url,
            audit_mode=audit_mode.value,
            valid=False,
            error="URL must not contain spaces, newlines, tabs, or control characters.",
            url_policy=None,
        )
    if not normalized_url.lower().startswith(("http://", "https://")):
        return AuditRequestValidation(
            raw_url=original_url,
            normalized_url=normalized_url,
            audit_mode=audit_mode.value,
            valid=False,
            error="URL must start with http:// or https://.",
            url_policy=None,
        )

    policy = evaluate_url_policy(normalized_url, audit_mode)
    if not policy.fetch_allowed:
        return AuditRequestValidation(
            raw_url=original_url,
            normalized_url=normalized_url,
            audit_mode=audit_mode.value,
            valid=False,
            error=policy.reason,
            url_policy=policy.to_dict(),
        )

    return AuditRequestValidation(
        raw_url=original_url,
        normalized_url=normalized_url,
        audit_mode=audit_mode.value,
        valid=True,
        error=None,
        url_policy=policy.to_dict(),
    )
