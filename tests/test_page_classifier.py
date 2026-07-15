from app.crawler.page_classifier import classify_page


def test_classifies_homepage_from_root_url() -> None:
    classification = classify_page(
        "https://example.gov.in/",
        {"title": "Example Department", "headings": [{"text": "Example Department"}]},
    )

    assert classification.primary_type == "homepage"
    assert "homepage" in classification.page_types
    assert classification.confidence == 0.95


def test_classifies_contact_and_policy_pages_from_content() -> None:
    contact = classify_page(
        "https://example.gov.in/node/12",
        {
            "title": "Directory",
            "headings": [{"text": "Contact Us"}],
            "visible_text_sample": "Email and telephone directory",
        },
    )
    privacy = classify_page(
        "https://example.gov.in/privacy-policy",
        {"title": "Privacy Policy", "headings": [], "visible_text_sample": ""},
    )

    assert "contact" in contact.page_types
    assert contact.primary_type == "contact"
    assert "privacy" in privacy.page_types


def test_classifies_document_pages_from_file_links() -> None:
    classification = classify_page(
        "https://example.gov.in/publications",
        {
            "title": "Publications",
            "file_links": [{"href": "/docs/report.pdf", "text": "Annual Report"}],
        },
    )

    assert "documents" in classification.page_types
    assert any("document" in evidence.lower() for evidence in classification.evidence)


def test_shared_home_navigation_does_not_classify_inner_page_as_homepage() -> None:
    classification = classify_page(
        "https://example.gov.in/services",
        {
            "title": "Citizen Services",
            "headings": [{"text": "Citizen Services"}],
            "visible_text_sample": "Home About Contact Help Citizen Services",
        },
    )

    assert "homepage" not in classification.page_types
    assert classification.primary_type == "services"


def test_shared_navigation_does_not_classify_unrelated_content_page() -> None:
    classification = classify_page(
        "https://example.gov.in/news/launch",
        {
            "title": "Programme Launch",
            "headings": [{"text": "Programme Launch"}],
            "visible_text_sample": "Home About Contact Feedback Help",
        },
    )

    assert classification.primary_type == "content"
    assert classification.page_types == ["content"]
