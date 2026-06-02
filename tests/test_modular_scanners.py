from app.scanners.accessibility.a01_alt_text import check as check_a01
from app.scanners.cybersecurity.s01_https import check as check_s01
from app.scanners.quality.q05_last_updated import check as check_q05
from app.scanners.quality.q21_domain import check as check_q21


def test_q05_last_updated_passes_when_signal_present() -> None:
    finding = check_q05({"has_last_updated": True})

    assert finding.clause_id == "Q05"
    assert finding.status == "pass"
    assert finding.method == "rule"


def test_q21_readiness_mode_is_advisory_not_blocking() -> None:
    finding = check_q21(
        {
            "final_url": "https://example.com",
            "domain_policy_status": "manual",
            "url_policy": {"hostname": "example.com"},
        }
    )

    assert finding.status == "manual"
    assert finding.confidence == 0.95
    assert "advisory" in finding.evidence


def test_q21_official_mode_fails_non_eligible_domain() -> None:
    finding = check_q21(
        {
            "final_url": "https://example.com",
            "domain_policy_status": "fail",
        }
    )

    assert finding.status == "fail"
    assert "not eligible" in finding.evidence


def test_a01_fails_when_images_are_missing_alt_attributes() -> None:
    finding = check_a01(
        {
            "image_count": 3,
            "images_missing_alt": 2,
            "images_empty_alt": 0,
        }
    )

    assert finding.status == "fail"
    assert "2 of 3" in finding.evidence


def test_s01_fails_when_page_is_not_https() -> None:
    finding = check_s01({"is_https": False, "final_url": "http://example.com"})

    assert finding.clause_id == "S02"
    assert finding.sub_check_id == "S02.https_hsts"
    assert finding.status == "fail"
    assert finding.severity == "critical"
