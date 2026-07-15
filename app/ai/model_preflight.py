from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urljoin

import requests

from app.core.config import AppSettings, get_settings


@dataclass(frozen=True)
class AIModelPreflightResult:
    """Runtime readiness check for the configured AI adapter."""

    adapter: str
    ready_to_benchmark: bool
    endpoint_url: str | None = None
    model_name: str | None = None
    checks: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0",
            "adapter": self.adapter,
            "ready_to_benchmark": self.ready_to_benchmark,
            "endpoint_url": self.endpoint_url,
            "model_name": self.model_name,
            "checks": self.checks,
            "errors": self.errors,
            "warnings": self.warnings,
            "note": (
                "Preflight checks runtime adapter availability only. It does not "
                "prove benchmark accuracy or allow scoring by itself."
            ),
        }


def _ollama_tags_url(base_url: str) -> str:
    return urljoin(base_url.rstrip("/") + "/", "api/tags")


def _ollama_model_names(payload: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for model in payload.get("models") or []:
        if not isinstance(model, dict):
            continue
        raw_name = model.get("name") or model.get("model")
        if raw_name:
            names.append(str(raw_name))
    return sorted(dict.fromkeys(names))


def _ollama_model_available(model_names: list[str], required_model: str) -> bool:
    required = required_model.strip().lower()
    for model_name in model_names:
        normalized = model_name.strip().lower()
        if normalized == required:
            return True
        if normalized.split(":", 1)[0] == required:
            return True
    return False


def _preflight_ollama(
    settings: AppSettings,
    *,
    default_model: str,
    request_get: Callable[..., Any],
) -> AIModelPreflightResult:
    endpoint = str(settings.ai_endpoint_url or "http://127.0.0.1:11434")
    model_name = settings.ai_model_name or default_model
    tags_url = _ollama_tags_url(endpoint)
    checks: dict[str, Any] = {
        "kind": "ollama",
        "tags_url": tags_url,
        "endpoint_reachable": False,
        "model_available": False,
        "available_models": [],
    }
    errors: list[str] = []
    warnings: list[str] = []
    try:
        response = request_get(tags_url, timeout=min(float(settings.ai_timeout_seconds), 10.0))
        checks["http_status"] = getattr(response, "status_code", None)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Ollama /api/tags response was not a JSON object.")
        model_names = _ollama_model_names(payload)
        checks["endpoint_reachable"] = True
        checks["available_models"] = model_names
        checks["model_available"] = _ollama_model_available(model_names, model_name)
        if not checks["model_available"]:
            errors.append(f"configured Ollama model is not installed: {model_name}")
    except Exception as error:
        errors.append(f"Ollama endpoint preflight failed: {error}")

    if settings.ai_adapter == "layered_local":
        warnings.append(
            "layered_local uses local deterministic adapters for RAG/NLP, browser, accessibility and document tasks; Ollama is used only for VLM tasks."
        )
    return AIModelPreflightResult(
        adapter=settings.ai_adapter,
        ready_to_benchmark=not errors,
        endpoint_url=endpoint,
        model_name=model_name,
        checks=checks,
        errors=errors,
        warnings=warnings,
    )


def _preflight_http_json(
    settings: AppSettings,
    *,
    request_get: Callable[..., Any],
) -> AIModelPreflightResult:
    endpoint = str(settings.ai_endpoint_url or "")
    checks: dict[str, Any] = {
        "kind": "http_json",
        "endpoint_configured": bool(endpoint),
        "endpoint_replied_to_get": False,
    }
    errors: list[str] = []
    warnings: list[str] = [
        "custom HTTP JSON adapters are finally validated by benchmark execution because GET health semantics are project-specific."
    ]
    if not endpoint:
        errors.append("GIGW_AUDITOR_AI_ENDPOINT_URL is required for http_json.")
    else:
        try:
            response = request_get(endpoint, timeout=min(float(settings.ai_timeout_seconds), 10.0))
            checks["endpoint_replied_to_get"] = True
            checks["http_status"] = getattr(response, "status_code", None)
            if int(getattr(response, "status_code", 599)) >= 500:
                errors.append(f"custom endpoint returned server error: {response.status_code}")
        except Exception as error:
            warnings.append(f"custom endpoint did not reply to GET preflight: {error}")

    return AIModelPreflightResult(
        adapter=settings.ai_adapter,
        ready_to_benchmark=not errors,
        endpoint_url=endpoint or None,
        model_name=settings.ai_model_name or "configured-http-json-model",
        checks=checks,
        errors=errors,
        warnings=warnings,
    )


def preflight_ai_model(
    settings: AppSettings | None = None,
    *,
    request_get: Callable[..., Any] = requests.get,
) -> AIModelPreflightResult:
    """Check whether the configured AI adapter is ready to run benchmarks."""

    settings = settings or get_settings()
    adapter = settings.ai_adapter
    if adapter == "none":
        return AIModelPreflightResult(
            adapter=adapter,
            ready_to_benchmark=False,
            errors=["no AI adapter is configured"],
            checks={"kind": "none"},
        )
    if adapter in {
        "local_engine",
        "local_accessibility",
        "local_browser",
        "local_document",
        "local_nlp",
        "local_rag",
    }:
        return AIModelPreflightResult(
            adapter=adapter,
            ready_to_benchmark=True,
            model_name=adapter,
            checks={"kind": "local_builtin", "external_endpoint_required": False},
            warnings=[
                "local deterministic adapter can be benchmarked without an external model endpoint."
            ],
        )
    if adapter == "http_json":
        return _preflight_http_json(settings, request_get=request_get)
    if adapter == "ollama_json":
        return _preflight_ollama(settings, default_model="llama3.1", request_get=request_get)
    if adapter in {"ollama_vision_json", "layered_local"}:
        return _preflight_ollama(settings, default_model="llava", request_get=request_get)
    return AIModelPreflightResult(
        adapter=adapter,
        ready_to_benchmark=False,
        errors=[f"unsupported AI adapter: {adapter}"],
        checks={"kind": "unsupported"},
    )
