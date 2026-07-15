from __future__ import annotations

from app.ai.adapters import (
    AIAdapter,
    AbstainingAIAdapter,
    HttpJsonAIAdapter,
    OllamaJsonAIAdapter,
    OllamaVisionJsonAIAdapter,
)
from app.ai.layered import LayeredAIAdapter
from app.ai.local_accessibility import LocalAccessibilityMappingAdapter
from app.ai.local_browser import LocalBrowserJudgementAdapter
from app.ai.local_document import LocalDocumentJudgementAdapter
from app.ai.local_nlp import LocalNLPBoundedAdapter
from app.ai.local_rag import LocalRAGBoundedAdapter
from app.ai.local_visual import LocalVisualEvidenceAdapter
from app.core.config import AppSettings, get_settings


def build_ai_adapter_from_settings(settings: AppSettings | None = None) -> AIAdapter:
    """Build the configured AI adapter without allowing unsafe defaults."""

    settings = settings or get_settings()
    if settings.ai_adapter == "local_engine":
        return LayeredAIAdapter(
            routes={
                "nlp": LocalRAGBoundedAdapter(),
                "vlm": LocalVisualEvidenceAdapter(),
                "accessibility_engine": LocalAccessibilityMappingAdapter(),
                "browser_automation": LocalBrowserJudgementAdapter(),
                "backend_audit": LocalDocumentJudgementAdapter(),
            },
            adapter_id="local_engine/evidence_bound_deterministic_layers",
        )
    if settings.ai_adapter == "local_rag":
        return LocalRAGBoundedAdapter()
    if settings.ai_adapter == "local_nlp":
        return LocalNLPBoundedAdapter()
    if settings.ai_adapter == "local_accessibility":
        return LocalAccessibilityMappingAdapter()
    if settings.ai_adapter == "local_browser":
        return LocalBrowserJudgementAdapter()
    if settings.ai_adapter == "local_document":
        return LocalDocumentJudgementAdapter()
    if settings.ai_adapter == "local_vlm":
        return LocalVisualEvidenceAdapter()
    if settings.ai_adapter == "http_json":
        return HttpJsonAIAdapter(
            endpoint_url=str(settings.ai_endpoint_url),
            model_name=settings.ai_model_name or "configured-http-json-model",
            timeout_seconds=float(settings.ai_timeout_seconds),
        )
    if settings.ai_adapter == "ollama_json":
        return OllamaJsonAIAdapter(
            base_url=str(settings.ai_endpoint_url),
            model_name=settings.ai_model_name or "llama3.1",
            timeout_seconds=float(settings.ai_timeout_seconds),
        )
    if settings.ai_adapter == "ollama_vision_json":
        return OllamaVisionJsonAIAdapter(
            base_url=str(settings.ai_endpoint_url),
            model_name=settings.ai_model_name or "llava",
            timeout_seconds=float(settings.ai_timeout_seconds),
            settings=settings,
        )
    if settings.ai_adapter == "layered_local":
        return LayeredAIAdapter(
            routes={
                "nlp": LocalRAGBoundedAdapter(),
                "accessibility_engine": LocalAccessibilityMappingAdapter(),
                "browser_automation": LocalBrowserJudgementAdapter(),
                "backend_audit": LocalDocumentJudgementAdapter(),
                "vlm": OllamaVisionJsonAIAdapter(
                    base_url=str(settings.ai_endpoint_url),
                    model_name=settings.ai_model_name or "llava",
                    timeout_seconds=float(settings.ai_timeout_seconds),
                    settings=settings,
                ),
            }
        )
    return AbstainingAIAdapter()
