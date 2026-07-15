import hashlib
from dataclasses import dataclass

from app.storage.artifacts import (
    AuditArtifactManifest,
    AuditArtifactStore,
    validate_artifact_manifest,
)


@dataclass
class FakePage:
    requested_url: str
    final_url: str
    html: str | None


@dataclass
class FakeCrawlResult:
    pages: list[FakePage]


def test_artifact_store_writes_html_snapshots_and_strips_page_html(tmp_path) -> None:
    store = AuditArtifactStore(tmp_path)
    page = FakePage(
        requested_url="https://example.gov.in/",
        final_url="https://example.gov.in/",
        html="<html><body>Evidence</body></html>",
    )

    snapshots = store.write_crawl_html_snapshots("ar_test", FakeCrawlResult([page]))

    assert len(snapshots) == 1
    assert snapshots[0]["page_url"] == "https://example.gov.in/"
    assert snapshots[0]["sha256"]
    assert page.html is None
    snapshot_path = tmp_path / "ar_test" / "html"
    assert any(snapshot_path.iterdir())


def test_html_snapshot_hash_matches_persisted_bytes_with_newlines(tmp_path) -> None:
    store = AuditArtifactStore(tmp_path)
    page = FakePage(
        requested_url="https://example.gov.in/",
        final_url="https://example.gov.in/",
        html="<html>\n<body>\nEvidence\n</body>\n</html>",
    )

    snapshots = store.write_crawl_html_snapshots("ar_test", FakeCrawlResult([page]))
    persisted_path = next((tmp_path / "ar_test" / "html").iterdir())

    assert snapshots[0]["sha256"] == hashlib.sha256(persisted_path.read_bytes()).hexdigest()


def test_artifact_store_collects_screenshot_metadata(tmp_path) -> None:
    screenshot = tmp_path / "screen.png"
    screenshot.write_bytes(b"fake-png")
    store = AuditArtifactStore(tmp_path)

    screenshots = store.collect_screenshots(
        [
            {
                "final_url": "https://example.gov.in/",
                "screenshot_path": str(screenshot),
            }
        ]
    )

    assert screenshots == [
        {
            "page_url": "https://example.gov.in/",
            "path": str(screenshot),
            "exists": True,
            "bytes": len(b"fake-png"),
            "sha256": hashlib.sha256(b"fake-png").hexdigest(),
            "page_index": 1,
        }
    ]


def test_artifact_store_writes_clean_bounded_text_snapshots(tmp_path) -> None:
    store = AuditArtifactStore(tmp_path)
    page = FakePage(
        requested_url="https://example.gov.in/",
        final_url="https://example.gov.in/",
        html="<html><body><h1>Department</h1><p>Citizen service information.</p></body></html>",
    )

    snapshots = store.write_crawl_text_snapshots(
        "ar_test",
        FakeCrawlResult([page]),
        max_chars_per_page=25,
    )

    assert len(snapshots) == 1
    assert snapshots[0]["characters"] == 25
    assert snapshots[0]["truncated"] is True
    assert page.html is not None
    text_path = tmp_path / "ar_test" / "text"
    assert any(text_path.iterdir())


def test_artifact_store_collects_responsive_screenshot_metadata(tmp_path) -> None:
    desktop = tmp_path / "desktop.png"
    mobile = tmp_path / "mobile.png"
    desktop.write_bytes(b"desktop")
    mobile.write_bytes(b"mobile")
    store = AuditArtifactStore(tmp_path)

    screenshots = store.collect_screenshots(
        [
            {
                "final_url": "https://example.gov.in/",
                "screenshot_path": str(desktop),
                "responsive_snapshots": [
                    {
                        "name": "mobile",
                        "viewport": {"width": 390, "height": 844},
                        "screenshot_path": str(mobile),
                    }
                ],
            }
        ]
    )

    assert len(screenshots) == 2
    assert screenshots[1]["viewport_name"] == "mobile"
    assert screenshots[1]["exists"] is True
    assert screenshots[1]["sha256"]


def test_artifact_store_collects_browser_scenario_screenshot_metadata(tmp_path) -> None:
    scenario = tmp_path / "print.png"
    scenario.write_bytes(b"print")
    store = AuditArtifactStore(tmp_path)

    screenshots = store.collect_screenshots(
        [
            {
                "final_url": "https://example.gov.in/",
                "browser_scenarios": [
                    {
                        "name": "print",
                        "screenshot_path": str(scenario),
                        "related_gigw_clauses": ["Q20"],
                    }
                ],
            }
        ]
    )

    assert screenshots == [
        {
            "page_url": "https://example.gov.in/",
            "path": str(scenario),
            "exists": True,
            "bytes": len(b"print"),
            "sha256": hashlib.sha256(b"print").hexdigest(),
            "page_index": 1,
            "scenario_index": 1,
            "scenario_name": "print",
            "related_gigw_clauses": ["Q20"],
        }
    ]


def test_validate_artifact_manifest_detects_missing_and_tampered_artifacts(tmp_path) -> None:
    intact = tmp_path / "intact.txt"
    tampered = tmp_path / "tampered.txt"
    intact.write_bytes(b"intact")
    tampered.write_bytes(b"changed")
    manifest = {
        "text_snapshots": [
            {
                "path": str(tampered),
                "sha256": hashlib.sha256(b"original").hexdigest(),
            }
        ],
        "files": {
            "intact": str(intact),
            "missing": str(tmp_path / "missing.json"),
        },
        "file_hashes": {
            "intact": hashlib.sha256(b"intact").hexdigest(),
        },
    }

    result = validate_artifact_manifest(manifest)

    assert result["valid"] is False
    assert result["checked_snapshot_count"] == 1
    assert result["checked_file_count"] == 2
    assert result["missing_count"] == 1
    assert result["hash_mismatch_count"] == 1


def test_artifact_manifest_add_file_records_named_file_hash(tmp_path) -> None:
    store = AuditArtifactStore(tmp_path)
    manifest = AuditArtifactManifest("ar_hash", str(store.run_dir("ar_hash")))
    path = store.write_json("ar_hash", "engine.json", {"valid": True})

    manifest.add_file("engine", path)

    payload = manifest.to_dict()
    assert payload["files"]["engine"] == str(path)
    assert payload["file_hashes"]["engine"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert validate_artifact_manifest(payload)["valid"] is True


def test_validate_artifact_manifest_detects_named_file_hash_mismatch(tmp_path) -> None:
    file_path = tmp_path / "named.json"
    file_path.write_text('{"valid": true}', encoding="utf-8")
    manifest = {
        "files": {"named": str(file_path)},
        "file_hashes": {"named": hashlib.sha256(b"different").hexdigest()},
    }

    result = validate_artifact_manifest(manifest)

    assert result["valid"] is False
    assert result["checked_file_count"] == 1
    assert result["hash_mismatch_count"] == 1
