from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_AUDIT_DB_PATH = DEFAULT_DATA_DIR / "audit_runs.sqlite3"
DEFAULT_ARTIFACT_ROOT = DEFAULT_DATA_DIR / "audit_artifacts"
DEFAULT_CRAWLER_USER_AGENT = "GIGW-AuditAI/0.2 (+local pre-audit crawler)"
DEFAULT_JOB_MAX_WORKERS = 2
DEFAULT_JOB_MAX_PENDING = 10
DEFAULT_JOB_MAX_RUNTIME_SECONDS = 2700.0
DEFAULT_AI_ADAPTER = "local_engine"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_AI_TIMEOUT_SECONDS = 60.0
DEFAULT_AI_VISUAL_MAX_BYTES = 5 * 1024 * 1024


def _path_from_env(name: str, default: Path) -> Path:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    path = Path(raw_value).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _positive_int_from_env(name: str, default: int) -> int:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer.") from error
    if value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _positive_float_from_env(name: str, default: float) -> float:
    raw_value = os.environ.get(name)
    if not raw_value:
        return default
    try:
        value = float(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive number.") from error
    if value <= 0:
        raise ValueError(f"{name} must be a positive number.")
    return value


@dataclass(frozen=True)
class AppSettings:
    project_root: Path
    data_dir: Path
    audit_db_path: Path
    artifact_root: Path
    crawler_user_agent: str
    job_max_workers: int
    job_max_pending: int
    ai_adapter: str
    ai_endpoint_url: str | None
    ai_model_name: str | None
    ai_timeout_seconds: float
    ai_visual_max_bytes: int
    job_max_runtime_seconds: float = DEFAULT_JOB_MAX_RUNTIME_SECONDS
    ai_benchmark_file: Path | None = None
    ai_adapter_report_path: Path | None = None
    ai_layer_readiness_report_path: Path | None = None
    ai_rag_report_path: Path | None = None
    ai_nlp_report_path: Path | None = None
    ai_vlm_report_path: Path | None = None
    ai_browser_report_path: Path | None = None
    ai_accessibility_report_path: Path | None = None
    ai_document_report_path: Path | None = None

    def to_dict(self) -> dict[str, str]:
        return {
            "project_root": str(self.project_root),
            "data_dir": str(self.data_dir),
            "audit_db_path": str(self.audit_db_path),
            "artifact_root": str(self.artifact_root),
            "crawler_user_agent": self.crawler_user_agent,
            "job_max_workers": self.job_max_workers,
            "job_max_pending": self.job_max_pending,
            "job_max_runtime_seconds": self.job_max_runtime_seconds,
            "ai_adapter": self.ai_adapter,
            "ai_endpoint_url": self.ai_endpoint_url,
            "ai_model_name": self.ai_model_name,
            "ai_timeout_seconds": self.ai_timeout_seconds,
            "ai_visual_max_bytes": self.ai_visual_max_bytes,
            "ai_benchmark_file": str(self.ai_benchmark_file) if self.ai_benchmark_file else None,
            "ai_adapter_report_path": (
                str(self.ai_adapter_report_path) if self.ai_adapter_report_path else None
            ),
            "ai_layer_readiness_report_path": (
                str(self.ai_layer_readiness_report_path)
                if self.ai_layer_readiness_report_path
                else None
            ),
            "ai_rag_report_path": str(self.ai_rag_report_path) if self.ai_rag_report_path else None,
            "ai_nlp_report_path": str(self.ai_nlp_report_path) if self.ai_nlp_report_path else None,
            "ai_vlm_report_path": str(self.ai_vlm_report_path) if self.ai_vlm_report_path else None,
            "ai_browser_report_path": (
                str(self.ai_browser_report_path) if self.ai_browser_report_path else None
            ),
            "ai_accessibility_report_path": (
                str(self.ai_accessibility_report_path)
                if self.ai_accessibility_report_path
                else None
            ),
            "ai_document_report_path": (
                str(self.ai_document_report_path) if self.ai_document_report_path else None
            ),
        }


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    data_dir = _path_from_env("GIGW_AUDITOR_DATA_DIR", DEFAULT_DATA_DIR)
    audit_db_path = _path_from_env("GIGW_AUDITOR_DB_PATH", data_dir / "audit_runs.sqlite3")
    artifact_root = _path_from_env("GIGW_AUDITOR_ARTIFACT_ROOT", data_dir / "audit_artifacts")
    crawler_user_agent = os.environ.get("GIGW_AUDITOR_USER_AGENT", DEFAULT_CRAWLER_USER_AGENT)
    job_max_workers = _positive_int_from_env("GIGW_AUDITOR_JOB_MAX_WORKERS", DEFAULT_JOB_MAX_WORKERS)
    job_max_pending = _positive_int_from_env("GIGW_AUDITOR_JOB_MAX_PENDING", DEFAULT_JOB_MAX_PENDING)
    job_max_runtime_seconds = _positive_float_from_env(
        "GIGW_AUDITOR_JOB_MAX_RUNTIME_SECONDS",
        DEFAULT_JOB_MAX_RUNTIME_SECONDS,
    )
    ai_adapter = os.environ.get("GIGW_AUDITOR_AI_ADAPTER", DEFAULT_AI_ADAPTER).strip().lower()
    ai_endpoint_url = os.environ.get("GIGW_AUDITOR_AI_ENDPOINT_URL") or None
    ai_model_name = os.environ.get("GIGW_AUDITOR_AI_MODEL") or None
    ai_timeout_seconds = _positive_float_from_env(
        "GIGW_AUDITOR_AI_TIMEOUT_SECONDS",
        DEFAULT_AI_TIMEOUT_SECONDS,
    )
    ai_visual_max_bytes = _positive_int_from_env(
        "GIGW_AUDITOR_AI_VISUAL_MAX_BYTES",
        DEFAULT_AI_VISUAL_MAX_BYTES,
    )
    ai_benchmark_file = (
        _path_from_env("GIGW_AUDITOR_AI_BENCHMARK_FILE", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_BENCHMARK_FILE")
        else None
    )
    ai_adapter_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_ADAPTER_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_ADAPTER_REPORT")
        else None
    )
    ai_layer_readiness_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_LAYER_READINESS_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_LAYER_READINESS_REPORT")
        else None
    )
    ai_rag_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_RAG_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_RAG_REPORT")
        else None
    )
    ai_nlp_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_NLP_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_NLP_REPORT")
        else None
    )
    ai_vlm_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_VLM_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_VLM_REPORT")
        else None
    )
    ai_browser_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_BROWSER_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_BROWSER_REPORT")
        else None
    )
    ai_accessibility_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_ACCESSIBILITY_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_ACCESSIBILITY_REPORT")
        else None
    )
    ai_document_report_path = (
        _path_from_env("GIGW_AUDITOR_AI_DOCUMENT_REPORT", PROJECT_ROOT)
        if os.environ.get("GIGW_AUDITOR_AI_DOCUMENT_REPORT")
        else None
    )
    if job_max_pending < job_max_workers:
        raise ValueError("GIGW_AUDITOR_JOB_MAX_PENDING must be greater than or equal to job workers.")
    allowed_ai_adapters = {
        "none",
        "http_json",
        "local_engine",
        "local_accessibility",
        "local_browser",
        "local_document",
        "local_vlm",
        "local_nlp",
        "local_rag",
        "ollama_json",
        "ollama_vision_json",
        "layered_local",
    }
    if ai_adapter not in allowed_ai_adapters:
        raise ValueError(
            "GIGW_AUDITOR_AI_ADAPTER must be one of: "
            + ", ".join(sorted(allowed_ai_adapters))
            + "."
        )
    if ai_adapter == "http_json" and not ai_endpoint_url:
        raise ValueError("GIGW_AUDITOR_AI_ENDPOINT_URL is required when GIGW_AUDITOR_AI_ADAPTER=http_json.")
    if ai_adapter in {"ollama_json", "ollama_vision_json", "layered_local"} and not ai_endpoint_url:
        ai_endpoint_url = DEFAULT_OLLAMA_BASE_URL
    return AppSettings(
        project_root=PROJECT_ROOT,
        data_dir=data_dir,
        audit_db_path=audit_db_path,
        artifact_root=artifact_root,
        crawler_user_agent=crawler_user_agent,
        job_max_workers=job_max_workers,
        job_max_pending=job_max_pending,
        job_max_runtime_seconds=job_max_runtime_seconds,
        ai_adapter=ai_adapter,
        ai_endpoint_url=ai_endpoint_url,
        ai_model_name=ai_model_name,
        ai_timeout_seconds=ai_timeout_seconds,
        ai_visual_max_bytes=ai_visual_max_bytes,
        ai_benchmark_file=ai_benchmark_file,
        ai_adapter_report_path=ai_adapter_report_path,
        ai_layer_readiness_report_path=ai_layer_readiness_report_path,
        ai_rag_report_path=ai_rag_report_path,
        ai_nlp_report_path=ai_nlp_report_path,
        ai_vlm_report_path=ai_vlm_report_path,
        ai_browser_report_path=ai_browser_report_path,
        ai_accessibility_report_path=ai_accessibility_report_path,
        ai_document_report_path=ai_document_report_path,
    )


def reset_settings_cache() -> None:
    get_settings.cache_clear()
