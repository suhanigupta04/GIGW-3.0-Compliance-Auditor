from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.ai.adapters import AIAdapter, AbstainingAIAdapter


def _judgement_layer(task: dict[str, Any]) -> str:
    processing_layers = task.get("processing_layers") or {}
    judgement = processing_layers.get("judgement") or {}
    layer = str(judgement.get("layer") or task.get("primary_method") or "").strip().lower()
    return layer or "unknown"


@dataclass(frozen=True)
class LayeredAIAdapter:
    """Route separate AI judgement layers to separate adapters."""

    routes: dict[str, AIAdapter]
    fallback: AIAdapter = field(
        default_factory=lambda: AbstainingAIAdapter(adapter_id="abstain/no_layer_adapter_configured")
    )
    adapter_id: str = "layered/separate_ai_judgement_adapters"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        layer = _judgement_layer(task)
        adapter = self.routes.get(layer, self.fallback)
        candidate = adapter.generate(task)
        candidate.setdefault("adapter_id", getattr(adapter, "adapter_id", adapter.__class__.__name__))
        candidate.setdefault("routed_judgement_layer", layer)
        return candidate
