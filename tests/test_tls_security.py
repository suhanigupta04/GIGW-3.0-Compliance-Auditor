from app.core.enums import AuditMode
from app.security.tls import PassiveSecurityConfig, collect_tls_metadata


def test_collect_tls_metadata_uses_injected_runner_after_policy_validation() -> None:
    def fake_runner(hostname: str, port: int, timeout_seconds: float) -> dict:
        assert hostname == "example.gov.in"
        assert port == 443
        assert timeout_seconds == 5.0
        return {
            "tls_version": "TLSv1.3",
            "cipher": {"name": "TLS_AES_256_GCM_SHA384", "protocol": "TLSv1.3", "secret_bits": 256},
            "certificate": {
                "sha256": "abc123",
                "subject": {"commonName": "example.gov.in"},
                "issuer": {"commonName": "Example CA"},
                "subject_alt_names": ["example.gov.in"],
            },
        }

    result = collect_tls_metadata(
        "https://example.gov.in/",
        PassiveSecurityConfig(
            audit_mode=AuditMode.READINESS,
            timeout_seconds=5.0,
            validate_public_dns=False,
        ),
        runner=fake_runner,
    ).to_dict()

    assert result["status"] == "completed"
    assert result["tls_version"] == "TLSv1.3"
    assert result["certificate"]["sha256"] == "abc123"


def test_collect_tls_metadata_marks_http_as_not_applicable() -> None:
    result = collect_tls_metadata(
        "http://example.gov.in/",
        PassiveSecurityConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
    )

    assert result.status == "not_applicable"
    assert "HTTPS" in result.error


def test_collect_tls_metadata_blocks_unsafe_url() -> None:
    result = collect_tls_metadata(
        "file:///secret",
        PassiveSecurityConfig(audit_mode=AuditMode.READINESS, validate_public_dns=False),
    )

    assert result.status == "blocked"
    assert result.error
