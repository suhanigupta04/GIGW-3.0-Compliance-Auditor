from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.ai.benchmark_readiness import build_default_ai_layer_readiness_policies
from app.core.config import AppSettings, get_settings


AI_LAYER_ORDER = (
    "rag_mapping",
    "nlp_judgement",
    "vlm_judgement",
    "browser_judgement",
    "accessibility_mapping",
    "document_judgement",
)


LAYER_DESCRIPTIONS = {
    "rag_mapping": "Retrieves and cites official GIGW clause context for audit tasks.",
    "nlp_judgement": "Analyses textual website evidence against clause-specific rubrics.",
    "vlm_judgement": "Analyses rendered screenshots and visual evidence.",
    "browser_judgement": "Analyses interactive browser evidence such as focus and keyboard behaviour.",
    "accessibility_mapping": "Maps accessibility-engine outputs to GIGW accessibility clauses.",
    "document_judgement": "Analyses downloadable document evidence when document checks are enabled.",
}


@dataclass(frozen=True)
class AIModelRoute:
    layer_id: str
    adapter_id: str
    model_name: str | None = None
    endpoint_url: str | None = None
    local_builtin: bool = False
    visual_capable: bool = False
    route_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_id": self.layer_id,
            "adapter_id": self.adapter_id,
            "model_name": self.model_name,
            "endpoint_url": self.endpoint_url,
            "local_builtin": self.local_builtin,
            "visual_capable": self.visual_capable,
            "route_note": self.route_note,
        }


def _route(
    layer_id: str,
    adapter_id: str,
    settings: AppSettings,
    *,
    local_builtin: bool = False,
    visual_capable: bool = False,
    route_note: str = "",
) -> AIModelRoute:
    model_name = settings.ai_model_name
    if adapter_id == "ollama_json" and not model_name:
        model_name = "llama3.1"
    if adapter_id in {"ollama_vision_json", "layered_local"} and not model_name:
        model_name = "llava"
    if adapter_id == "http_json" and not model_name:
        model_name = "configured-http-json-model"
    return AIModelRoute(
        layer_id=layer_id,
        adapter_id=adapter_id,
        model_name=model_name,
        endpoint_url=str(settings.ai_endpoint_url) if settings.ai_endpoint_url else None,
        local_builtin=local_builtin,
        visual_capable=visual_capable,
        route_note=route_note,
    )


def build_configured_ai_model_routes(
    settings: AppSettings | None = None,
) -> dict[str, AIModelRoute]:
    """Return the model route configured for each AI layer.

    This function is intentionally conservative. A route means the code knows
    which adapter is responsible for a layer; it does not mean the layer is
    scoring-safe. Benchmark readiness is evaluated separately.
    """

    settings = settings or get_settings()
    adapter = settings.ai_adapter
    if adapter == "none":
        return {}

    if adapter == "local_rag":
        return {
            "rag_mapping": _route(
                "rag_mapping",
                adapter,
                settings,
                local_builtin=True,
                route_note="Local bounded GIGW catalog retrieval.",
            ),
            "nlp_judgement": _route(
                "nlp_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Local bounded text judgement using retrieved GIGW context.",
            ),
        }

    if adapter == "local_engine":
        return {
            "rag_mapping": _route(
                "rag_mapping",
                adapter,
                settings,
                local_builtin=True,
                route_note="Default local engine route: official catalog retrieval.",
            ),
            "nlp_judgement": _route(
                "nlp_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Default local engine route: bounded text judgement.",
            ),
            "vlm_judgement": _route(
                "vlm_judgement",
                adapter,
                settings,
                local_builtin=True,
                visual_capable=True,
                route_note="Default local engine route: screenshot evidence mapping.",
            ),
            "browser_judgement": _route(
                "browser_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Default local engine route: rendered-browser evidence mapping.",
            ),
            "accessibility_mapping": _route(
                "accessibility_mapping",
                adapter,
                settings,
                local_builtin=True,
                route_note="Default local engine route: axe/WCAG evidence mapping.",
            ),
            "document_judgement": _route(
                "document_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Default local engine route: document/backend evidence mapping.",
            ),
        }

    if adapter == "local_nlp":
        return {
            "nlp_judgement": _route(
                "nlp_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Local bounded NLP judgement adapter.",
            ),
        }

    if adapter == "local_accessibility":
        return {
            "accessibility_mapping": _route(
                "accessibility_mapping",
                adapter,
                settings,
                local_builtin=True,
                route_note="Local deterministic accessibility-engine evidence mapping.",
            ),
        }

    if adapter == "local_browser":
        return {
            "browser_judgement": _route(
                "browser_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Local deterministic rendered-browser evidence mapping.",
            ),
        }

    if adapter == "local_document":
        return {
            "document_judgement": _route(
                "document_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Local deterministic backend/document evidence mapping.",
            ),
        }

    if adapter == "local_vlm":
        return {
            "vlm_judgement": _route(
                "vlm_judgement",
                adapter,
                settings,
                local_builtin=True,
                visual_capable=True,
                route_note="Local deterministic screenshot evidence mapping.",
            ),
        }

    if adapter == "http_json":
        return {
            layer_id: _route(
                layer_id,
                adapter,
                settings,
                route_note="External JSON model endpoint; visual capability is not assumed.",
            )
            for layer_id in (
                "rag_mapping",
                "nlp_judgement",
                "browser_judgement",
                "accessibility_mapping",
                "document_judgement",
            )
        }

    if adapter == "ollama_json":
        return {
            layer_id: _route(
                layer_id,
                adapter,
                settings,
                route_note="Local Ollama text model route.",
            )
            for layer_id in (
                "rag_mapping",
                "nlp_judgement",
                "browser_judgement",
                "accessibility_mapping",
                "document_judgement",
            )
        }

    if adapter == "ollama_vision_json":
        return {
            "vlm_judgement": _route(
                "vlm_judgement",
                adapter,
                settings,
                visual_capable=True,
                route_note="Local Ollama vision model route for screenshot evidence.",
            )
        }

    if adapter == "layered_local":
        return {
            "rag_mapping": _route(
                "rag_mapping",
                adapter,
                settings,
                local_builtin=True,
                route_note="Layered route: local bounded GIGW retrieval.",
            ),
            "nlp_judgement": _route(
                "nlp_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Layered route: local bounded text judgement.",
            ),
            "browser_judgement": _route(
                "browser_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Layered route: local rendered-browser evidence mapping.",
            ),
            "accessibility_mapping": _route(
                "accessibility_mapping",
                adapter,
                settings,
                local_builtin=True,
                route_note="Layered route: local accessibility-engine evidence mapping.",
            ),
            "document_judgement": _route(
                "document_judgement",
                adapter,
                settings,
                local_builtin=True,
                route_note="Layered route: local backend/document evidence mapping.",
            ),
            "vlm_judgement": _route(
                "vlm_judgement",
                adapter,
                settings,
                visual_capable=True,
                route_note="Layered route: Ollama vision model for screenshots.",
            ),
        }

    return {}


def _benchmark_layer_ready(
    benchmark_readiness: dict[str, Any] | None,
    layer_id: str,
) -> tuple[bool, list[str], dict[str, Any] | None]:
    if not benchmark_readiness:
        return (
            False,
            [
                "reviewed_benchmark_corpus_not_attached",
                "adapter_benchmark_report_not_attached",
            ],
            None,
        )
    if benchmark_readiness.get("load_error"):
        return (
            False,
            [f"readiness_artifact_error: {benchmark_readiness.get('load_error')}"],
            None,
        )
    layers = benchmark_readiness.get("layers") or {}
    layer = layers.get(layer_id) if isinstance(layers, dict) else None
    if not isinstance(layer, dict):
        return False, ["layer_benchmark_readiness_missing"], None
    ready = bool(layer.get("ready_for_scoring"))
    violations = [str(value) for value in layer.get("violations") or []]
    if not ready and not violations:
        violations = ["benchmark_readiness_gate_not_passed"]
    return ready, violations, layer


def build_ai_model_deployment_status(
    benchmark_readiness: dict[str, Any] | None = None,
    preflight_status: dict[str, Any] | None = None,
    settings: AppSettings | None = None,
    matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarise configured model routes and scoring deployment gates.

    A layer is ``ready_for_scoring`` only when both conditions are true:
    a model route is configured for that layer, and the reviewed benchmark
    readiness gate for that layer has passed. This prevents unbenchmarked
    RAG/NLP/VLM outputs from silently becoming compliance findings.
    """

    settings = settings or get_settings()
    policies = build_default_ai_layer_readiness_policies(matrix)
    routes = build_configured_ai_model_routes(settings)
    layers: dict[str, dict[str, Any]] = {}
    preflight_ready = (
        bool(preflight_status.get("ready_to_benchmark"))
        if isinstance(preflight_status, dict)
        else None
    )
    preflight_errors = [
        str(error)
        for error in (preflight_status or {}).get("errors", [])
    ] if isinstance(preflight_status, dict) else []

    for layer_id in AI_LAYER_ORDER:
        route = routes.get(layer_id)
        benchmark_ready, benchmark_blockers, benchmark_layer = _benchmark_layer_ready(
            benchmark_readiness,
            layer_id,
        )
        blocking_reasons: list[str] = []
        if route is None:
            blocking_reasons.append("model_route_not_configured")
        if not benchmark_ready:
            blocking_reasons.extend(benchmark_blockers)
        preflight_blocks_layer = (
            route is not None
            and preflight_ready is False
            and (
                settings.ai_adapter in {"http_json", "ollama_json", "ollama_vision_json"}
                or (settings.ai_adapter == "layered_local" and layer_id == "vlm_judgement")
            )
        )
        if preflight_blocks_layer:
            blocking_reasons.append("model_runtime_preflight_failed")
            blocking_reasons.extend(f"preflight_error: {error}" for error in preflight_errors)
        ready_for_scoring = route is not None and benchmark_ready and not preflight_blocks_layer
        policy = policies[layer_id]
        layers[layer_id] = {
            "schema_version": "1.0",
            "layer_id": layer_id,
            "description": LAYER_DESCRIPTIONS[layer_id],
            "route_configured": route is not None,
            "ready_for_scoring": ready_for_scoring,
            "deployment_status": "scoring_ready" if ready_for_scoring else "blocked",
            "adapter_id": route.adapter_id if route else None,
            "model_name": route.model_name if route else None,
            "endpoint_url": route.endpoint_url if route else None,
            "local_builtin": route.local_builtin if route else False,
            "visual_capable": route.visual_capable if route else False,
            "route": route.to_dict() if route else None,
            "benchmark_ready": benchmark_ready,
            "benchmark_readiness": benchmark_layer,
            "preflight_attached": isinstance(preflight_status, dict),
            "preflight_ready_to_benchmark": preflight_ready,
            "preflight_blocks_scoring": preflight_blocks_layer,
            "preflight_errors": preflight_errors if preflight_blocks_layer else [],
            "required_clause_count": len(policy.required_clause_ids),
            "required_clause_ids": sorted(policy.required_clause_ids),
            "blocking_reasons": blocking_reasons,
        }

    ready_layer_ids = [
        layer_id
        for layer_id, layer in layers.items()
        if layer["ready_for_scoring"]
    ]
    configured_layer_ids = [
        layer_id
        for layer_id, layer in layers.items()
        if layer["route_configured"]
    ]
    return {
        "schema_version": "1.0",
        "ai_adapter": settings.ai_adapter,
        "configured_layer_ids": configured_layer_ids,
        "ready_for_scoring": len(ready_layer_ids) == len(AI_LAYER_ORDER),
        "preflight": preflight_status,
        "layers": layers,
        "summary": {
            "layer_count": len(layers),
            "configured_layer_count": len(configured_layer_ids),
            "ready_layer_count": len(ready_layer_ids),
            "blocked_layer_ids": [
                layer_id
                for layer_id in AI_LAYER_ORDER
                if layer_id not in ready_layer_ids
            ],
            "preflight_attached": isinstance(preflight_status, dict),
            "preflight_ready_to_benchmark": preflight_ready,
            "deployment_note": (
                "Model deployment is gated per AI layer. A configured adapter only "
                "creates a route; the layer can affect scoring only after reviewed "
                "benchmark readiness passes for that same layer."
            ),
            "training_note": (
                "No model training is claimed by this runtime status. External or "
                "local open-source models must be trained or selected separately and "
                "then benchmarked with reviewed GIGW cases before deployment for scoring."
            ),
        },
    }
