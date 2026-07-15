from app.security.headers import collect_security_header_evidence


def test_collect_security_header_evidence_counts_present_and_missing_headers() -> None:
    evidence = collect_security_header_evidence(
        {
            "pages": [
                {
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "headers": {
                        "strict-transport-security": "max-age=31536000",
                        "content-security-policy": "default-src 'self'",
                        "x-content-type-options": "nosniff",
                    },
                },
                {
                    "final_url": "https://example.gov.in/contact",
                    "status": "completed",
                    "headers": {
                        "x-frame-options": "DENY",
                    },
                },
            ]
        }
    )

    assert evidence["status"] == "completed"
    assert evidence["checked_page_count"] == 2
    assert evidence["present_counts"]["strict-transport-security"] == 1
    assert evidence["present_counts"]["content-security-policy"] == 1
    assert evidence["missing_counts"]["strict-transport-security"] == 1
    assert evidence["summary"]["all_pages_hsts"] is False
    assert evidence["summary"]["all_pages_csp"] is False


def test_collect_security_header_evidence_handles_empty_crawl() -> None:
    evidence = collect_security_header_evidence({"pages": []})

    assert evidence["status"] == "not_available"
    assert evidence["checked_page_count"] == 0
    assert evidence["pages"] == []
