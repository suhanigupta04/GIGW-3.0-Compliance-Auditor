from app.crawler.page_fingerprint import fingerprint_page


def test_page_fingerprint_detects_same_content_with_different_urls() -> None:
    signals = {
        "title": "Citizen Services",
        "h1_tags": ["Citizen Services"],
        "visible_text_sample": "Apply for certificates and track applications.",
        "word_count": 120,
        "headings": [{"level": 1}, {"level": 2}],
        "link_count": 24,
        "image_count": 3,
        "form_count": 1,
    }

    first = fingerprint_page("https://example.gov.in/services", signals)
    second = fingerprint_page("https://example.gov.in/services?utm_source=x", signals)

    assert first.content_fingerprint == second.content_fingerprint
    assert first.template_fingerprint == second.template_fingerprint


def test_page_fingerprint_separates_content_from_template() -> None:
    base = {
        "headings": [{"level": 1}, {"level": 2}],
        "link_count": 22,
        "image_count": 2,
        "form_count": 0,
        "word_count": 100,
    }
    first = fingerprint_page(
        "https://example.gov.in/about",
        {
            **base,
            "title": "About Us",
            "h1_tags": ["About Us"],
            "visible_text_sample": "About the department.",
        },
    )
    second = fingerprint_page(
        "https://example.gov.in/contact",
        {
            **base,
            "title": "Contact Us",
            "h1_tags": ["Contact Us"],
            "visible_text_sample": "Contact the department.",
        },
    )

    assert first.content_fingerprint != second.content_fingerprint
    assert first.template_fingerprint == second.template_fingerprint
