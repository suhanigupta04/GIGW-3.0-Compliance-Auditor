from app.core.enums import AuditMode, AuditStatus
from app.crawler.url_policy import evaluate_url_policy


def test_readiness_mode_allows_public_non_government_domain_as_advisory() -> None:
    policy = evaluate_url_policy("https://example.com", AuditMode.READINESS)

    assert policy.fetch_allowed is True
    assert policy.domain_status == AuditStatus.MANUAL


def test_official_pre_audit_fails_non_government_domain_without_blocking_fetch() -> None:
    policy = evaluate_url_policy("https://example.com", AuditMode.OFFICIAL_PRE_AUDIT)

    assert policy.fetch_allowed is True
    assert policy.domain_status == AuditStatus.FAIL


def test_official_pre_audit_passes_gov_domain() -> None:
    policy = evaluate_url_policy("https://www.india.gov.in/", AuditMode.OFFICIAL_PRE_AUDIT)

    assert policy.fetch_allowed is True
    assert policy.domain_status == AuditStatus.PASS


def test_public_modes_block_localhost_but_staging_allows_it() -> None:
    public_policy = evaluate_url_policy("http://localhost:8501", AuditMode.READINESS)
    staging_policy = evaluate_url_policy("http://localhost:8501", AuditMode.STAGING)

    assert public_policy.fetch_allowed is False
    assert staging_policy.fetch_allowed is True

