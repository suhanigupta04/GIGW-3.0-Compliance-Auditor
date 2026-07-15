from __future__ import annotations

from pathlib import Path

from app.ai.deployment import (
    AI_LAYER_ORDER,
    build_ai_model_deployment_status,
    build_configured_ai_model_routes,
)
from app.core.config import AppSettings


def _settings(adapter: str, *, model: str | None = None) -> AppSettings:
    root = Path("C:/Users/suhan/gigw-auditor")
    return AppSettings(
        project_root=root,
        data_dir=root / "data",
        audit_db_path=root / "data" / "audit_runs.sqlite3",
        artifact_root=root / "data" / "audit_artifacts",
        crawler_user_agent="test-agent",
        job_max_workers=2,
        job_max_pending=10,
        ai_adapter=adapter,
        ai_endpoint_url="http://127.0.0.1:11434"
        if adapter in {"ollama_json", "ollama_vision_json", "layered_local"}
        else "http://model.example/api"
        if adapter == "http_json"
        else None,
        ai_model_name=model,
        ai_timeout_seconds=60.0,
        ai_visual_max_bytes=5 * 1024 * 1024,
    )


def _readiness(*ready_layers: str) -> dict:
    return {
        "schema_version": "1.0",
        "layers": {
            layer_id: {
                "ready_for_scoring": layer_id in ready_layers,
                "violations": []
                if layer_id in ready_layers
                else ["benchmark_readiness_gate_not_passed"],
            }
            for layer_id in AI_LAYER_ORDER
        },
    }


def test_no_adapter_configures_no_ai_model_routes() -> None:
    status = build_ai_model_deployment_status(settings=_settings("none"))

    assert status["configured_layer_ids"] == []
    assert status["ready_for_scoring"] is False
    assert status["summary"]["configured_layer_count"] == 0
    assert set(status["summary"]["blocked_layer_ids"]) == set(AI_LAYER_ORDER)
    assert "model_route_not_configured" in status["layers"]["vlm_judgement"][
        "blocking_reasons"
    ]


def test_layered_local_routes_all_local_layers_and_vlm_without_claiming_benchmark_readiness() -> None:
    status = build_ai_model_deployment_status(settings=_settings("layered_local"))

    assert status["configured_layer_ids"] == [
        "rag_mapping",
        "nlp_judgement",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    ]
    assert status["layers"]["rag_mapping"]["local_builtin"] is True
    assert status["layers"]["browser_judgement"]["local_builtin"] is True
    assert status["layers"]["accessibility_mapping"]["local_builtin"] is True
    assert status["layers"]["document_judgement"]["local_builtin"] is True
    assert status["layers"]["vlm_judgement"]["visual_capable"] is True
    assert status["layers"]["vlm_judgement"]["ready_for_scoring"] is False
    assert "reviewed_benchmark_corpus_not_attached" in status["layers"]["vlm_judgement"][
        "blocking_reasons"
    ]


def test_local_engine_routes_all_benchmarked_deterministic_layers() -> None:
    status = build_ai_model_deployment_status(
        benchmark_readiness=_readiness(
            "rag_mapping",
            "nlp_judgement",
            "vlm_judgement",
            "browser_judgement",
            "accessibility_mapping",
            "document_judgement",
        ),
        preflight_status={"ready_to_benchmark": True, "errors": []},
        settings=_settings("local_engine"),
    )

    assert status["configured_layer_ids"] == [
        "rag_mapping",
        "nlp_judgement",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    ]
    assert status["summary"]["ready_layer_count"] == 6
    assert status["layers"]["rag_mapping"]["ready_for_scoring"] is True
    assert status["layers"]["nlp_judgement"]["ready_for_scoring"] is True
    assert status["layers"]["vlm_judgement"]["route_configured"] is True
    assert status["layers"]["vlm_judgement"]["visual_capable"] is True
    assert status["layers"]["vlm_judgement"]["ready_for_scoring"] is True
    assert status["layers"]["browser_judgement"]["ready_for_scoring"] is True
    assert status["layers"]["accessibility_mapping"]["ready_for_scoring"] is True
    assert status["layers"]["document_judgement"]["ready_for_scoring"] is True


def test_layer_becomes_scoring_ready_only_when_route_and_benchmark_gate_both_pass() -> None:
    status = build_ai_model_deployment_status(
        benchmark_readiness=_readiness("vlm_judgement"),
        settings=_settings("ollama_vision_json", model="llava:latest"),
    )

    assert status["layers"]["vlm_judgement"]["route_configured"] is True
    assert status["layers"]["vlm_judgement"]["benchmark_ready"] is True
    assert status["layers"]["vlm_judgement"]["ready_for_scoring"] is True
    assert status["summary"]["ready_layer_count"] == 1
    assert "rag_mapping" in status["summary"]["blocked_layer_ids"]
    assert "model_route_not_configured" in status["layers"]["rag_mapping"][
        "blocking_reasons"
    ]


def test_runtime_preflight_failure_blocks_external_route_even_when_benchmark_passes() -> None:
    status = build_ai_model_deployment_status(
        benchmark_readiness=_readiness("vlm_judgement"),
        preflight_status={
            "ready_to_benchmark": False,
            "errors": ["configured Ollama model is not installed: llava"],
        },
        settings=_settings("ollama_vision_json", model="llava"),
    )

    vlm = status["layers"]["vlm_judgement"]

    assert vlm["route_configured"] is True
    assert vlm["benchmark_ready"] is True
    assert vlm["ready_for_scoring"] is False
    assert vlm["preflight_blocks_scoring"] is True
    assert "model_runtime_preflight_failed" in vlm["blocking_reasons"]
    assert (
        "preflight_error: configured Ollama model is not installed: llava"
        in vlm["blocking_reasons"]
    )


def test_layered_local_preflight_failure_blocks_only_vlm_route() -> None:
    status = build_ai_model_deployment_status(
        benchmark_readiness=_readiness(
            "rag_mapping",
            "nlp_judgement",
            "browser_judgement",
            "accessibility_mapping",
            "document_judgement",
            "vlm_judgement",
        ),
        preflight_status={
            "ready_to_benchmark": False,
            "errors": ["Ollama endpoint preflight failed: connection refused"],
        },
        settings=_settings("layered_local", model="llava"),
    )

    assert status["layers"]["rag_mapping"]["ready_for_scoring"] is True
    assert status["layers"]["nlp_judgement"]["ready_for_scoring"] is True
    assert status["layers"]["browser_judgement"]["ready_for_scoring"] is True
    assert status["layers"]["accessibility_mapping"]["ready_for_scoring"] is True
    assert status["layers"]["document_judgement"]["ready_for_scoring"] is True
    assert status["layers"]["vlm_judgement"]["ready_for_scoring"] is False
    assert status["layers"]["vlm_judgement"]["preflight_blocks_scoring"] is True


def test_text_ollama_routes_text_layers_but_not_vlm() -> None:
    routes = build_configured_ai_model_routes(_settings("ollama_json", model="mistral"))

    assert "rag_mapping" in routes
    assert "nlp_judgement" in routes
    assert "accessibility_mapping" in routes
    assert "document_judgement" in routes
    assert "vlm_judgement" not in routes


def test_direct_local_layer_adapters_configure_only_their_layer() -> None:
    accessibility = build_configured_ai_model_routes(_settings("local_accessibility"))
    browser = build_configured_ai_model_routes(_settings("local_browser"))
    document = build_configured_ai_model_routes(_settings("local_document"))

    assert list(accessibility) == ["accessibility_mapping"]
    assert accessibility["accessibility_mapping"].local_builtin is True
    assert list(browser) == ["browser_judgement"]
    assert browser["browser_judgement"].local_builtin is True
    assert list(document) == ["document_judgement"]
    assert document["document_judgement"].local_builtin is True
