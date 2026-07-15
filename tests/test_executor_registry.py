from app.engine.executor_registry import (
    ClauseExecutorRegistration,
    build_clause_executor_registry,
    validate_clause_executor_registry,
)


def test_clause_executor_registry_is_valid_and_truthful_about_coverage() -> None:
    validation = validate_clause_executor_registry()
    summary = validation.summary

    assert validation.valid is True
    assert validation.errors == []
    assert summary["catalog_clause_count"] == 88
    assert summary["executor_count"] >= 20
    assert summary["executable_clause_count"] < 88
    assert summary["implemented_or_partial_without_executor_count"] == 0
    assert summary["implemented_or_partial_without_executor_clause_ids"] == []
    assert "registry describes executable adapters" in summary["registry_note"]


def test_clause_executor_registry_includes_current_adapter_layers() -> None:
    validation = validate_clause_executor_registry()
    source_counts = validation.summary["source_layer_counts"]
    method_counts = validation.summary["current_method_counts"]

    assert source_counts["acquired_evidence"] == 45
    assert source_counts["browser_evidence"] == 1
    assert source_counts["accessibility_engine"] == 1
    assert "legacy_page_signal" not in source_counts
    assert validation.summary["transitional_executor_clause_ids"] == []
    assert method_counts["browser_automation"] >= 1
    assert method_counts["accessibility_engine"] >= 1


def test_clause_executor_registry_rejects_unknown_clause() -> None:
    registry = (
        *build_clause_executor_registry(),
        ClauseExecutorRegistration(
            executor_id="broken.unknown_clause",
            clause_ids=("NOPE",),
            source_layer="test",
            current_method="rule",
            required_inputs=("crawl",),
            description="Invalid test executor.",
        ),
    )

    validation = validate_clause_executor_registry(registry)

    assert validation.valid is False
    assert any("unknown clause_id NOPE" in error for error in validation.errors)
