from app.core.enums import AuditMode
from app.pipeline.input_validation import validate_audit_request


def test_audit_request_validation_accepts_fetchable_public_url() -> None:
    validation = validate_audit_request(" https://example.com/path ", AuditMode.READINESS)

    assert validation.valid is True
    assert validation.normalized_url == "https://example.com/path"
    assert validation.error is None
    assert validation.url_policy["fetch_allowed"] is True


def test_audit_request_validation_rejects_missing_scheme() -> None:
    validation = validate_audit_request("example.com", AuditMode.READINESS)

    assert validation.valid is False
    assert "http://" in validation.error


def test_audit_request_validation_rejects_raw_whitespace_inside_url() -> None:
    validation = validate_audit_request("https://example.com/a path", AuditMode.READINESS)

    assert validation.valid is False
    assert "spaces" in validation.error


def test_audit_request_validation_rejects_localhost_in_public_mode() -> None:
    validation = validate_audit_request("http://localhost:8501", AuditMode.READINESS)

    assert validation.valid is False
    assert validation.url_policy["fetch_allowed"] is False
    assert validation.error


def test_audit_request_validation_allows_localhost_in_staging_mode() -> None:
    validation = validate_audit_request("http://localhost:8501", AuditMode.STAGING)

    assert validation.valid is True
    assert validation.url_policy["fetch_allowed"] is True
