from app.evidence.vlm_manifest import build_vlm_screenshot_manifest


def test_vlm_screenshot_manifest_uses_rendered_screenshots_and_visual_clause_targets() -> None:
    manifest = build_vlm_screenshot_manifest(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "title": "Home",
                "screenshot_path": "data/audit_artifacts/run/screenshots/home.png",
                "viewport": {"width": 1366, "height": 768},
                "responsive_snapshots": [
                    {
                        "name": "mobile",
                        "screenshot_path": "data/audit_artifacts/run/screenshots/home-mobile.png",
                        "viewport": {"width": 390, "height": 844},
                    }
                ],
            },
            {
                "status": "completed",
                "final_url": "https://example.gov.in/contact",
                "title": "Contact",
            },
        ],
        {
            "targets": [
                {
                    "url": "https://example.gov.in/",
                    "page_types": ["homepage"],
                    "target_reasons": ["homepage", "seed_url"],
                }
            ]
        },
    )

    assert manifest["schema_version"] == "1.0"
    assert manifest["status"] == "ready"
    assert manifest["screenshot_input_count"] == 2
    assert "Q01" in manifest["visual_clause_ids"]
    assert "A16" in manifest["visual_clause_ids"]
    assert manifest["screenshot_inputs"][0]["page_types"] == ["homepage"]
    assert manifest["screenshot_inputs"][0]["status"] == "ready_for_vlm"
    assert manifest["screenshot_inputs"][1]["viewport_name"] == "mobile"


def test_vlm_screenshot_manifest_reports_missing_screenshots() -> None:
    manifest = build_vlm_screenshot_manifest(
        [{"status": "completed", "final_url": "https://example.gov.in/"}],
        {"targets": []},
    )

    assert manifest["status"] == "missing_screenshots"
    assert manifest["screenshot_input_count"] == 0
    assert manifest["visual_clause_count"] >= 1
