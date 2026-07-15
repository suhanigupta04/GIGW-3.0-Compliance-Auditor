from __future__ import annotations

import base64
import hashlib
import mimetypes
from pathlib import Path
from typing import Any

from app.core.config import AppSettings, get_settings


SUPPORTED_IMAGE_MIME_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
}


def _safe_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _resolve_path(raw_path: str, settings: AppSettings) -> Path:
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = settings.project_root / path
    return path.resolve()


def _allowed_visual_path(path: Path, settings: AppSettings) -> bool:
    project_root = settings.project_root.resolve()
    artifact_root = settings.artifact_root.resolve()
    return _safe_relative_to(path, project_root) or _safe_relative_to(path, artifact_root)


def _mime_type(path: Path) -> str:
    guessed, _encoding = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def package_visual_input(
    visual_input: dict[str, Any],
    *,
    settings: AppSettings | None = None,
    include_data: bool = True,
) -> dict[str, Any]:
    """Return a model-safe visual input record with bounded embedded image data.

    Screenshot paths remain useful for local replay, but external/local model
    services often need bytes. This function embeds image bytes only when the
    file is inside the project/artifact area, has a supported image type, and is
    under the configured byte limit. Otherwise it records the precise reason.
    """

    settings = settings or get_settings()
    packaged = dict(visual_input)
    raw_path = str(visual_input.get("screenshot_path") or "").strip()
    packaged["image_transfer"] = {
        "mode": "metadata_only",
        "embedded": False,
        "reason": "screenshot_path_missing" if not raw_path else "not_attempted",
        "max_bytes": settings.ai_visual_max_bytes,
    }
    if not raw_path:
        return packaged

    path = _resolve_path(raw_path, settings)
    packaged["resolved_screenshot_path"] = str(path)
    if not _allowed_visual_path(path, settings):
        packaged["image_transfer"] = {
            "mode": "metadata_only",
            "embedded": False,
            "reason": "screenshot_path_outside_project_or_artifact_root",
            "max_bytes": settings.ai_visual_max_bytes,
        }
        return packaged
    if not path.exists() or not path.is_file():
        packaged["image_transfer"] = {
            "mode": "metadata_only",
            "embedded": False,
            "reason": "screenshot_file_not_found",
            "max_bytes": settings.ai_visual_max_bytes,
        }
        return packaged

    byte_count = path.stat().st_size
    mime_type = _mime_type(path)
    image_transfer = {
        "mode": "metadata_only",
        "embedded": False,
        "reason": "embedding_disabled" if not include_data else "not_attempted",
        "mime_type": mime_type,
        "byte_count": byte_count,
        "max_bytes": settings.ai_visual_max_bytes,
    }
    if mime_type not in SUPPORTED_IMAGE_MIME_TYPES:
        image_transfer["reason"] = "unsupported_image_mime_type"
        packaged["image_transfer"] = image_transfer
        return packaged
    if byte_count > settings.ai_visual_max_bytes:
        image_transfer["reason"] = "screenshot_exceeds_visual_payload_limit"
        packaged["image_transfer"] = image_transfer
        return packaged

    content = path.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    image_transfer.update(
        {
            "mode": "embedded_base64_data_url" if include_data else "metadata_only",
            "embedded": include_data,
            "reason": None if include_data else "embedding_disabled",
            "sha256": digest,
        }
    )
    if include_data:
        image_transfer["data_url"] = (
            f"data:{mime_type};base64," + base64.b64encode(content).decode("ascii")
        )
    packaged["image_transfer"] = image_transfer
    return packaged


def package_visual_inputs(
    visual_inputs: list[dict[str, Any]] | None,
    *,
    settings: AppSettings | None = None,
    include_data: bool = True,
) -> list[dict[str, Any]]:
    return [
        package_visual_input(visual_input, settings=settings, include_data=include_data)
        for visual_input in visual_inputs or []
        if isinstance(visual_input, dict)
    ]


def data_url_to_base64_image(data_url: str) -> str:
    """Return the raw base64 image payload expected by local VLM APIs."""

    prefix, separator, payload = data_url.partition(",")
    if not separator or not prefix.startswith("data:image/") or ";base64" not in prefix:
        raise ValueError("visual input data_url must be a base64 image data URL.")
    if not payload:
        raise ValueError("visual input data_url is empty.")
    return payload
