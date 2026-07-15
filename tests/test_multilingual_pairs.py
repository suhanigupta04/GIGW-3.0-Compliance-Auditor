from app.evidence.multilingual_pairs import build_multilingual_pair_manifest


def _page(url: str, language: str, links: list[dict] | None = None, status: str = "completed") -> dict:
    return {
        "status": status,
        "final_url": url,
        "signals": {
            "language": language,
            "language_links": links or [],
        },
    }


def test_multilingual_pair_manifest_uses_explicit_links_and_marks_reciprocal_pairs() -> None:
    manifest = build_multilingual_pair_manifest(
        {
            "pages": [
                _page(
                    "https://example.gov.in/",
                    "en-IN",
                    [{"href": "/hi", "hreflang": "hi", "source": "link_alternate"}],
                ),
                _page(
                    "https://example.gov.in/hi",
                    "hi",
                    [{"href": "/", "text": "English"}],
                ),
            ]
        }
    )

    assert manifest["status"] == "collected"
    assert manifest["summary"]["completed_pair_count"] == 2
    assert manifest["summary"]["reciprocal_pair_count"] == 2
    english_to_hindi = next(
        pair
        for pair in manifest["pairs"]
        if pair["source_url"] == "https://example.gov.in/"
    )
    assert english_to_hindi["target_language"] == "hi"
    assert english_to_hindi["relation_basis"] == "hreflang"
    assert english_to_hindi["relation_confidence"] == 0.99
    assert english_to_hindi["reciprocal"] is True


def test_multilingual_pair_manifest_retains_unacquired_target_without_inventing_parity() -> None:
    manifest = build_multilingual_pair_manifest(
        {
            "pages": [
                _page(
                    "https://example.gov.in/",
                    "en",
                    [{"href": "/ta", "text": "தமிழ்"}],
                )
            ]
        }
    )

    pair = manifest["pairs"][0]
    assert pair["status"] == "target_not_acquired"
    assert pair["target_language"] == "ta"
    assert pair["relation_basis"] == "link_text"
    assert manifest["summary"]["unresolved_pair_count"] == 1
    assert "does not judge translation quality" in manifest["summary"]["evidence_note"]


def test_multilingual_pair_manifest_never_pairs_pages_without_language_link_evidence() -> None:
    manifest = build_multilingual_pair_manifest(
        {
            "pages": [
                _page("https://example.gov.in/", "en"),
                _page("https://example.gov.in/hi", "hi"),
            ]
        }
    )

    assert manifest["status"] == "not_available"
    assert manifest["pairs"] == []


def test_multilingual_pair_manifest_prefers_completed_target_record_across_crawl_passes() -> None:
    manifest = build_multilingual_pair_manifest(
        {
            "pages": [
                _page(
                    "https://example.gov.in/",
                    "en",
                    [{"href": "/hi", "hreflang": "hi"}],
                ),
                _page("https://example.gov.in/hi", "hi"),
            ]
        },
        {
            "pages": [
                _page("https://example.gov.in/hi", "hi", status="failed"),
            ]
        },
    )

    assert manifest["pairs"][0]["status"] == "completed_pair"
