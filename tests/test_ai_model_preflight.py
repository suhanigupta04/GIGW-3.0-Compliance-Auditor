from __future__ import annotations

import pytest

from app.ai.model_preflight import preflight_ai_model
from app.core.config import AppSettings


def _settings(
    *,
    adapter: str,
    endpoint: str | None = None,
    model: str | None = None,
) -> AppSettings:
    return AppSettings(
        project_root=__import__("pathlib").Path.cwd(),
        data_dir=__import__("pathlib").Path.cwd() / "data",
        audit_db_path=__import__("pathlib").Path.cwd() / "data" / "audit.sqlite3",
        artifact_root=__import__("pathlib").Path.cwd() / "data" / "audit_artifacts",
        crawler_user_agent="test",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter=adapter,
        ai_endpoint_url=endpoint,
        ai_model_name=model,
        ai_timeout_seconds=5.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )


class _Response:
    def __init__(self, status_code: int, payload: dict | None = None) -> None:
        self.status_code = status_code
        self._payload = payload or {}

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


def test_preflight_blocks_when_no_ai_adapter_is_configured() -> None:
    result = preflight_ai_model(_settings(adapter="none"))

    assert result.ready_to_benchmark is False
    assert result.errors == ["no AI adapter is configured"]
    assert result.to_dict()["schema_version"] == "1.0"


@pytest.mark.parametrize(
    "adapter",
    [
        "local_engine",
        "local_accessibility",
        "local_browser",
        "local_document",
        "local_nlp",
        "local_rag",
    ],
)
def test_preflight_allows_local_builtin_adapter_without_endpoint(adapter: str) -> None:
    result = preflight_ai_model(_settings(adapter=adapter))

    assert result.ready_to_benchmark is True
    assert result.checks["kind"] == "local_builtin"
    assert result.warnings


def test_preflight_ollama_adapter_accepts_available_model() -> None:
    def fake_get(url: str, timeout: float) -> _Response:
        assert url == "http://127.0.0.1:11434/api/tags"
        assert timeout == 5.0
        return _Response(200, {"models": [{"name": "llava:latest"}, {"model": "mistral"}]})

    result = preflight_ai_model(
        _settings(
            adapter="ollama_vision_json",
            endpoint="http://127.0.0.1:11434",
            model="llava",
        ),
        request_get=fake_get,
    )

    assert result.ready_to_benchmark is True
    assert result.model_name == "llava"
    assert result.checks["endpoint_reachable"] is True
    assert result.checks["model_available"] is True


def test_preflight_ollama_adapter_reports_missing_model() -> None:
    def fake_get(url: str, timeout: float) -> _Response:
        return _Response(200, {"models": [{"name": "llama3.1:latest"}]})

    result = preflight_ai_model(
        _settings(
            adapter="ollama_vision_json",
            endpoint="http://127.0.0.1:11434",
            model="moondream",
        ),
        request_get=fake_get,
    )

    assert result.ready_to_benchmark is False
    assert "configured Ollama model is not installed: moondream" in result.errors
    assert result.checks["available_models"] == ["llama3.1:latest"]


def test_preflight_ollama_adapter_reports_unreachable_endpoint() -> None:
    def fake_get(url: str, timeout: float) -> _Response:
        raise RuntimeError("connection refused")

    result = preflight_ai_model(
        _settings(adapter="ollama_json", endpoint="http://127.0.0.1:11434"),
        request_get=fake_get,
    )

    assert result.ready_to_benchmark is False
    assert result.errors
    assert "connection refused" in result.errors[0]


def test_preflight_http_json_warns_when_get_health_is_not_supported() -> None:
    def fake_get(url: str, timeout: float) -> _Response:
        raise RuntimeError("method not allowed")

    result = preflight_ai_model(
        _settings(
            adapter="http_json",
            endpoint="http://127.0.0.1:9999/generate",
            model="custom",
        ),
        request_get=fake_get,
    )

    assert result.ready_to_benchmark is True
    assert result.endpoint_url == "http://127.0.0.1:9999/generate"
    assert any("finally validated by benchmark execution" in item for item in result.warnings)


def test_preflight_http_json_blocks_server_error() -> None:
    def fake_get(url: str, timeout: float) -> _Response:
        return _Response(503, {"error": "down"})

    result = preflight_ai_model(
        _settings(adapter="http_json", endpoint="http://127.0.0.1:9999/generate"),
        request_get=fake_get,
    )

    assert result.ready_to_benchmark is False
    assert result.errors == ["custom endpoint returned server error: 503"]


def test_preflight_rejects_unknown_adapter() -> None:
    result = preflight_ai_model(_settings(adapter="unknown"))

    assert result.ready_to_benchmark is False
    assert result.errors == ["unsupported AI adapter: unknown"]
