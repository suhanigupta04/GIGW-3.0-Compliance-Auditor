from app.crawler.evidence_extractor import extract_html_signals
from tests.fixture_loader import load_fixture


def test_extracts_positive_homepage_signals_from_fixture() -> None:
    signals = extract_html_signals(load_fixture("sample_compliant_home.html"))

    assert signals["title"] == "Sample Department Portal | Government of India"
    assert signals["language"] == "en"
    assert signals["has_skip_navigation"] is True
    assert signals["has_contact_link"] is True
    assert signals["has_about_link"] is True
    assert signals["has_feedback_link"] is True
    assert signals["has_help_link"] is True
    assert signals["has_sitemap_link"] is True
    assert signals["has_search"] is True
    assert signals["has_last_updated"] is True
    assert signals["hindi_content_present"] is True
    assert signals["images_missing_alt"] == 0


def test_extracts_missing_homepage_signals_from_fixture() -> None:
    signals = extract_html_signals(load_fixture("sample_non_compliant_home.html"))

    assert signals["language"] is None
    assert signals["meta_description"] is None
    assert signals["has_skip_navigation"] is False
    assert signals["has_contact_link"] is False
    assert signals["has_search"] is False
    assert signals["images_missing_alt"] == 1
