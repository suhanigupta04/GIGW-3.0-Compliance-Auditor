from pathlib import Path

import pytest

from app.ai.adapters import HttpJsonAIAdapter, OllamaJsonAIAdapter, OllamaVisionJsonAIAdapter
from app.ai.factory import build_ai_adapter_from_settings
from app.ai.layered import LayeredAIAdapter
from app.ai.local_accessibility import LocalAccessibilityMappingAdapter
from app.ai.local_browser import LocalBrowserJudgementAdapter
from app.ai.local_document import LocalDocumentJudgementAdapter
from app.ai.local_nlp import LocalNLPBoundedAdapter
from app.ai.local_rag import LocalRAGBoundedAdapter
from app.ai.local_visual import LocalVisualEvidenceAdapter
from app.core.config import get_settings, reset_settings_cache
from app.crawler.link_checker import LinkCheckConfig
from app.crawler.site_crawler import CrawlConfig
from app.crawler.soft_404 import Soft404Config
from app.documents.fetcher import DocumentFetchConfig
from app.storage.artifacts import AuditArtifactStore
from app.storage.audit_store import AuditStore


def test_settings_defaults_point_inside_project(monkeypatch) -> None:
    for name in (
        "GIGW_AUDITOR_DATA_DIR",
        "GIGW_AUDITOR_DB_PATH",
        "GIGW_AUDITOR_ARTIFACT_ROOT",
        "GIGW_AUDITOR_USER_AGENT",
        "GIGW_AUDITOR_JOB_MAX_WORKERS",
        "GIGW_AUDITOR_JOB_MAX_PENDING",
        "GIGW_AUDITOR_JOB_MAX_RUNTIME_SECONDS",
        "GIGW_AUDITOR_AI_ADAPTER",
        "GIGW_AUDITOR_AI_ENDPOINT_URL",
        "GIGW_AUDITOR_AI_MODEL",
        "GIGW_AUDITOR_AI_TIMEOUT_SECONDS",
        "GIGW_AUDITOR_AI_VISUAL_MAX_BYTES",
        "GIGW_AUDITOR_AI_BENCHMARK_FILE",
        "GIGW_AUDITOR_AI_ADAPTER_REPORT",
        "GIGW_AUDITOR_AI_LAYER_READINESS_REPORT",
        "GIGW_AUDITOR_AI_RAG_REPORT",
        "GIGW_AUDITOR_AI_NLP_REPORT",
        "GIGW_AUDITOR_AI_VLM_REPORT",
        "GIGW_AUDITOR_AI_BROWSER_REPORT",
        "GIGW_AUDITOR_AI_ACCESSIBILITY_REPORT",
        "GIGW_AUDITOR_AI_DOCUMENT_REPORT",
    ):
        monkeypatch.delenv(name, raising=False)
    reset_settings_cache()
    settings = get_settings()

    assert settings.project_root.name == "gigw-auditor"
    assert settings.data_dir == settings.project_root / "data"
    assert settings.audit_db_path == settings.data_dir / "audit_runs.sqlite3"
    assert settings.artifact_root == settings.data_dir / "audit_artifacts"
    assert "GIGW-AuditAI" in settings.crawler_user_agent
    assert settings.job_max_workers == 2
    assert settings.job_max_pending == 10
    assert settings.job_max_runtime_seconds == 2700.0
    assert settings.ai_adapter == "local_engine"
    assert settings.ai_endpoint_url is None
    assert settings.ai_visual_max_bytes == 5 * 1024 * 1024
    assert settings.ai_benchmark_file is None
    assert settings.ai_adapter_report_path is None
    assert settings.ai_layer_readiness_report_path is None
    assert settings.ai_rag_report_path is None
    assert settings.ai_nlp_report_path is None
    assert settings.ai_vlm_report_path is None
    assert settings.ai_browser_report_path is None
    assert settings.ai_accessibility_report_path is None
    assert settings.ai_document_report_path is None
    default_adapter = build_ai_adapter_from_settings(settings)
    assert isinstance(default_adapter, LayeredAIAdapter)
    assert sorted(default_adapter.routes) == [
        "accessibility_engine",
        "backend_audit",
        "browser_automation",
        "nlp",
        "vlm",
    ]


def test_settings_support_environment_overrides(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_DATA_DIR", "runtime-data")
    monkeypatch.setenv("GIGW_AUDITOR_DB_PATH", "runtime-data/custom.sqlite3")
    monkeypatch.setenv("GIGW_AUDITOR_ARTIFACT_ROOT", "runtime-data/artifacts")
    monkeypatch.setenv("GIGW_AUDITOR_USER_AGENT", "CustomAuditBot/1.0")
    monkeypatch.setenv("GIGW_AUDITOR_JOB_MAX_WORKERS", "3")
    monkeypatch.setenv("GIGW_AUDITOR_JOB_MAX_PENDING", "12")
    monkeypatch.setenv("GIGW_AUDITOR_JOB_MAX_RUNTIME_SECONDS", "1800")
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "http_json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_ENDPOINT_URL", "http://127.0.0.1:11434/gigw")
    monkeypatch.setenv("GIGW_AUDITOR_AI_MODEL", "local-gigw-model")
    monkeypatch.setenv("GIGW_AUDITOR_AI_TIMEOUT_SECONDS", "45")
    monkeypatch.setenv("GIGW_AUDITOR_AI_VISUAL_MAX_BYTES", "2048")
    monkeypatch.setenv("GIGW_AUDITOR_AI_BENCHMARK_FILE", "benchmarks/reviewed.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER_REPORT", "benchmarks/adapter.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_LAYER_READINESS_REPORT", "benchmarks/layers.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_RAG_REPORT", "benchmarks/rag.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_NLP_REPORT", "benchmarks/nlp.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_VLM_REPORT", "benchmarks/vlm.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_BROWSER_REPORT", "benchmarks/browser.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_ACCESSIBILITY_REPORT", "benchmarks/accessibility.json")
    monkeypatch.setenv("GIGW_AUDITOR_AI_DOCUMENT_REPORT", "benchmarks/document.json")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.data_dir == settings.project_root / "runtime-data"
    assert settings.audit_db_path == settings.project_root / "runtime-data" / "custom.sqlite3"
    assert settings.artifact_root == settings.project_root / "runtime-data" / "artifacts"
    assert settings.crawler_user_agent == "CustomAuditBot/1.0"
    assert settings.job_max_workers == 3
    assert settings.job_max_pending == 12
    assert settings.job_max_runtime_seconds == 1800.0
    assert settings.ai_adapter == "http_json"
    assert settings.ai_endpoint_url == "http://127.0.0.1:11434/gigw"
    assert settings.ai_model_name == "local-gigw-model"
    assert settings.ai_timeout_seconds == 45
    assert settings.ai_visual_max_bytes == 2048
    assert settings.ai_benchmark_file == settings.project_root / "benchmarks" / "reviewed.json"
    assert settings.ai_adapter_report_path == settings.project_root / "benchmarks" / "adapter.json"
    assert (
        settings.ai_layer_readiness_report_path
        == settings.project_root / "benchmarks" / "layers.json"
    )
    assert settings.ai_rag_report_path == settings.project_root / "benchmarks" / "rag.json"
    assert settings.ai_nlp_report_path == settings.project_root / "benchmarks" / "nlp.json"
    assert settings.ai_vlm_report_path == settings.project_root / "benchmarks" / "vlm.json"
    assert settings.ai_browser_report_path == settings.project_root / "benchmarks" / "browser.json"
    assert settings.ai_accessibility_report_path == settings.project_root / "benchmarks" / "accessibility.json"
    assert settings.ai_document_report_path == settings.project_root / "benchmarks" / "document.json"
    assert isinstance(adapter, HttpJsonAIAdapter)
    assert adapter.endpoint_url == "http://127.0.0.1:11434/gigw"
    assert adapter.model_name == "local-gigw-model"

    reset_settings_cache()


def test_ai_http_adapter_requires_endpoint(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "http_json")
    monkeypatch.delenv("GIGW_AUDITOR_AI_ENDPOINT_URL", raising=False)

    with pytest.raises(ValueError, match="GIGW_AUDITOR_AI_ENDPOINT_URL"):
        get_settings()

    reset_settings_cache()


def test_ai_local_nlp_adapter_can_be_selected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_nlp")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_nlp"
    assert isinstance(adapter, LocalNLPBoundedAdapter)

    reset_settings_cache()


def test_ai_local_engine_adapter_routes_default_deterministic_layers(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_engine")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_engine"
    assert isinstance(adapter, LayeredAIAdapter)
    assert sorted(adapter.routes) == [
        "accessibility_engine",
        "backend_audit",
        "browser_automation",
        "nlp",
        "vlm",
    ]

    reset_settings_cache()


def test_ai_local_vlm_adapter_can_be_selected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_vlm")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_vlm"
    assert isinstance(adapter, LocalVisualEvidenceAdapter)

    reset_settings_cache()


def test_ai_local_rag_adapter_can_be_selected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_rag")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_rag"
    assert isinstance(adapter, LocalRAGBoundedAdapter)

    reset_settings_cache()


def test_ai_local_accessibility_adapter_can_be_selected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_accessibility")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_accessibility"
    assert isinstance(adapter, LocalAccessibilityMappingAdapter)

    reset_settings_cache()


def test_ai_local_browser_adapter_can_be_selected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_browser")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_browser"
    assert isinstance(adapter, LocalBrowserJudgementAdapter)

    reset_settings_cache()


def test_ai_local_document_adapter_can_be_selected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "local_document")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "local_document"
    assert isinstance(adapter, LocalDocumentJudgementAdapter)

    reset_settings_cache()


def test_ai_ollama_json_adapter_can_be_selected_with_local_default(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "ollama_json")
    monkeypatch.delenv("GIGW_AUDITOR_AI_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("GIGW_AUDITOR_AI_MODEL", "mistral-nemo")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "ollama_json"
    assert settings.ai_endpoint_url == "http://127.0.0.1:11434"
    assert isinstance(adapter, OllamaJsonAIAdapter)
    assert adapter.base_url == "http://127.0.0.1:11434"
    assert adapter.model_name == "mistral-nemo"

    reset_settings_cache()


def test_ai_ollama_vision_json_adapter_can_be_selected_with_local_default(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "ollama_vision_json")
    monkeypatch.delenv("GIGW_AUDITOR_AI_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("GIGW_AUDITOR_AI_MODEL", "llava")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "ollama_vision_json"
    assert settings.ai_endpoint_url == "http://127.0.0.1:11434"
    assert isinstance(adapter, OllamaVisionJsonAIAdapter)
    assert adapter.base_url == "http://127.0.0.1:11434"
    assert adapter.model_name == "llava"

    reset_settings_cache()


def test_ai_layered_local_adapter_routes_separate_local_layers(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "layered_local")
    monkeypatch.delenv("GIGW_AUDITOR_AI_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("GIGW_AUDITOR_AI_MODEL", "llava")

    settings = get_settings()
    adapter = build_ai_adapter_from_settings(settings)

    assert settings.ai_adapter == "layered_local"
    assert settings.ai_endpoint_url == "http://127.0.0.1:11434"
    assert isinstance(adapter, LayeredAIAdapter)
    assert sorted(adapter.routes) == [
        "accessibility_engine",
        "backend_audit",
        "browser_automation",
        "nlp",
        "vlm",
    ]

    reset_settings_cache()


def test_invalid_ai_adapter_is_rejected(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_AI_ADAPTER", "free_text_model")

    with pytest.raises(ValueError, match="GIGW_AUDITOR_AI_ADAPTER"):
        get_settings()

    reset_settings_cache()


def test_settings_preserve_absolute_environment_paths(monkeypatch, tmp_path) -> None:
    reset_settings_cache()
    db_path = tmp_path / "audits.sqlite3"
    artifact_root = tmp_path / "artifacts"
    monkeypatch.setenv("GIGW_AUDITOR_DB_PATH", str(db_path))
    monkeypatch.setenv("GIGW_AUDITOR_ARTIFACT_ROOT", str(artifact_root))

    settings = get_settings()

    assert settings.audit_db_path == Path(db_path)
    assert settings.artifact_root == Path(artifact_root)
    assert AuditStore().db_path == Path(db_path)
    assert AuditArtifactStore().root_dir == Path(artifact_root)

    reset_settings_cache()


def test_acquisition_configs_use_the_deployment_crawler_identity(monkeypatch) -> None:
    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_USER_AGENT", "CustomAuditBot/2.0")

    assert CrawlConfig().user_agent == "CustomAuditBot/2.0"
    assert LinkCheckConfig().user_agent == "CustomAuditBot/2.0"
    assert DocumentFetchConfig().user_agent == "CustomAuditBot/2.0"
    assert Soft404Config().user_agent == "CustomAuditBot/2.0"

    reset_settings_cache()
