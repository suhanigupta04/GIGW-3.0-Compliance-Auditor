from pathlib import Path

from app.ai.visual_payload import package_visual_input
from app.core.config import AppSettings


PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
    b"\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
    b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _settings(tmp_path: Path, max_bytes: int = 1024) -> AppSettings:
    return AppSettings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        audit_db_path=tmp_path / "data" / "audit.sqlite3",
        artifact_root=tmp_path / "data" / "audit_artifacts",
        crawler_user_agent="test-agent",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="none",
        ai_endpoint_url=None,
        ai_model_name=None,
        ai_timeout_seconds=60,
        ai_visual_max_bytes=max_bytes,
    )


def test_package_visual_input_embeds_bounded_project_screenshot(tmp_path) -> None:
    screenshot = tmp_path / "data" / "audit_artifacts" / "run" / "home.png"
    screenshot.parent.mkdir(parents=True)
    screenshot.write_bytes(PNG_1X1)

    packaged = package_visual_input(
        {
            "input_id": "vlm_input_001",
            "screenshot_path": str(screenshot),
            "page_url": "https://example.gov.in/",
        },
        settings=_settings(tmp_path),
    )

    transfer = packaged["image_transfer"]
    assert transfer["embedded"] is True
    assert transfer["mode"] == "embedded_base64_data_url"
    assert transfer["mime_type"] == "image/png"
    assert transfer["sha256"]
    assert transfer["data_url"].startswith("data:image/png;base64,")


def test_package_visual_input_records_missing_file_without_crashing(tmp_path) -> None:
    packaged = package_visual_input(
        {
            "input_id": "vlm_input_missing",
            "screenshot_path": "data/audit_artifacts/run/missing.png",
        },
        settings=_settings(tmp_path),
    )

    assert packaged["image_transfer"]["embedded"] is False
    assert packaged["image_transfer"]["reason"] == "screenshot_file_not_found"


def test_package_visual_input_refuses_oversized_screenshot(tmp_path) -> None:
    screenshot = tmp_path / "large.png"
    screenshot.write_bytes(PNG_1X1)

    packaged = package_visual_input(
        {
            "input_id": "vlm_input_large",
            "screenshot_path": str(screenshot),
        },
        settings=_settings(tmp_path, max_bytes=4),
    )

    assert packaged["image_transfer"]["embedded"] is False
    assert packaged["image_transfer"]["reason"] == "screenshot_exceeds_visual_payload_limit"
