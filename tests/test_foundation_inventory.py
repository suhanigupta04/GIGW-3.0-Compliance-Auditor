from pathlib import Path

from app.core.foundation_inventory import build_foundation_inventory


def test_foundation_inventory_accounts_for_canonical_layers() -> None:
    result = build_foundation_inventory()

    assert result.valid is True
    assert result.errors == []
    layer_ids = {layer["layer_id"] for layer in result.layers}
    assert layer_ids == {
        "knowledge",
        "input_pipeline",
        "evidence_storage",
        "audit_engine",
        "ai_engine",
        "interfaces",
    }
    assert result.summary["component_count"] >= 50
    assert result.summary["missing_required_component_count"] == 0
    ai_layer = next(layer for layer in result.layers if layer["layer_id"] == "ai_engine")
    ai_component_ids = {component["component_id"] for component in ai_layer["components"]}
    assert {"ai_scoring_gate", "ai_benchmark_suite", "vlm_deployment_gate"}.issubset(
        ai_component_ids
    )


def test_foundation_inventory_reports_hygiene_warnings_without_failing() -> None:
    result = build_foundation_inventory()

    assert result.valid is True
    if result.warnings:
        assert all(warning.startswith("workspace_hygiene:") for warning in result.warnings)


def test_foundation_inventory_fails_when_required_component_is_missing(tmp_path: Path) -> None:
    minimal_root = tmp_path / "project"
    minimal_root.mkdir()

    result = build_foundation_inventory(minimal_root)

    assert result.valid is False
    assert result.summary["missing_required_component_count"] > 0
    assert any("missing required component" in error for error in result.errors)
