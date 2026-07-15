from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.accessibility_engine_checks import run_accessibility_engine_checks
from app.scanners.browser_checks import BROWSER_CHECK_CLAUSES, run_browser_evidence_checks
from app.scanners.evidence_checks import EVIDENCE_CHECK_REGISTRY, run_acquired_evidence_checks


@dataclass(frozen=True)
class ClauseExecutorRegistration:
    executor_id: str
    clause_ids: tuple[str, ...]
    source_layer: str
    current_method: str
    required_inputs: tuple[str, ...]
    description: str
    can_emit_final_pass: bool = False
    can_emit_final_fail: bool = True
    can_emit_bounded_observation: bool = True
    transitional: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "executor_id": self.executor_id,
            "clause_ids": list(self.clause_ids),
            "source_layer": self.source_layer,
            "current_method": self.current_method,
            "required_inputs": list(self.required_inputs),
            "description": self.description,
            "can_emit_final_pass": self.can_emit_final_pass,
            "can_emit_final_fail": self.can_emit_final_fail,
            "can_emit_bounded_observation": self.can_emit_bounded_observation,
            "transitional": self.transitional,
        }


@dataclass(frozen=True)
class ExecutorRegistryValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    executors: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": self.summary,
            "executors": self.executors,
        }


def _matrix_entries_by_id(matrix: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    matrix = matrix or load_automation_matrix()
    return {
        str(entry.get("clause_id")): entry
        for entry in matrix.get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _accessibility_engine_clause_ids(matrix: dict[str, Any] | None = None) -> tuple[str, ...]:
    entries = _matrix_entries_by_id(matrix)
    return tuple(
        clause_id
        for clause_id, entry in entries.items()
        if entry.get("primary_method") == "accessibility_engine"
    )


def build_clause_executor_registry(
    matrix: dict[str, Any] | None = None,
) -> tuple[ClauseExecutorRegistration, ...]:
    """Return the current executable adapters without claiming complete GIGW coverage."""

    matrix = matrix or load_automation_matrix()
    matrix_by_id = _matrix_entries_by_id(matrix)
    acquired = tuple(
        ClauseExecutorRegistration(
            executor_id=f"acquired_evidence.{registration.clause_id.lower()}",
            clause_ids=(registration.clause_id,),
            source_layer="acquired_evidence",
            current_method=str(matrix_by_id.get(registration.clause_id, {}).get("primary_method") or "rule"),
            required_inputs=registration.required_inputs,
            description=registration.description,
            can_emit_final_pass=(
                matrix_by_id.get(registration.clause_id, {}).get("implementation_status")
                == "implemented"
            ),
            can_emit_final_fail=True,
            can_emit_bounded_observation=True,
        )
        for registration in EVIDENCE_CHECK_REGISTRY
    )
    browser = (
        ClauseExecutorRegistration(
            executor_id="browser_evidence.clause_targeted_observations",
            clause_ids=tuple(BROWSER_CHECK_CLAUSES),
            source_layer="browser_evidence",
            current_method="browser_automation",
            required_inputs=("browser_evidence",),
            description=(
                "Converts Playwright rendered observations, responsive scenarios, "
                "keyboard traversal, media and cross-browser evidence into bounded findings."
            ),
            can_emit_final_pass=False,
            can_emit_final_fail=True,
            can_emit_bounded_observation=True,
        ),
    )
    accessibility_engine = (
        ClauseExecutorRegistration(
            executor_id="accessibility_engine.axe_wcag_mapping",
            clause_ids=_accessibility_engine_clause_ids(matrix),
            source_layer="accessibility_engine",
            current_method="accessibility_engine",
            required_inputs=("external_accessibility_analyses",),
            description=(
                "Maps axe-core WCAG-tagged violations and incomplete results to official "
                "GIGW accessibility clauses through catalog WCAG references."
            ),
            can_emit_final_pass=False,
            can_emit_final_fail=True,
            can_emit_bounded_observation=True,
        ),
    )
    return (*acquired, *browser, *accessibility_engine)


def validate_clause_executor_registry(
    registry: tuple[ClauseExecutorRegistration, ...] | None = None,
    matrix: dict[str, Any] | None = None,
) -> ExecutorRegistryValidationResult:
    registry = registry or build_clause_executor_registry(matrix)
    matrix = matrix or load_automation_matrix()
    matrix_by_id = _matrix_entries_by_id(matrix)
    catalog_ids = {clause.clause_id for clause in get_clause_catalog().all()}
    errors: list[str] = []
    warnings: list[str] = []

    executor_ids = [registration.executor_id for registration in registry]
    for executor_id in sorted({item for item in executor_ids if executor_ids.count(item) > 1}):
        errors.append(f"Duplicate executor_id: {executor_id}.")

    executable_clause_ids: set[str] = set()
    clause_executor_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    method_counts: Counter[str] = Counter()
    transitional_clause_ids: set[str] = set()

    for registration in registry:
        if not registration.clause_ids:
            errors.append(f"{registration.executor_id}: clause_ids must not be empty.")
        if not registration.required_inputs:
            errors.append(f"{registration.executor_id}: required_inputs must not be empty.")
        source_counts[registration.source_layer] += 1
        method_counts[registration.current_method] += 1
        for clause_id in registration.clause_ids:
            executable_clause_ids.add(clause_id)
            clause_executor_counts[clause_id] += 1
            if registration.transitional:
                transitional_clause_ids.add(clause_id)
            if clause_id not in catalog_ids:
                errors.append(f"{registration.executor_id}: unknown clause_id {clause_id}.")
            if clause_id not in matrix_by_id:
                errors.append(f"{registration.executor_id}: missing automation matrix entry for {clause_id}.")

    implemented_or_partial = {
        clause_id
        for clause_id, entry in matrix_by_id.items()
        if entry.get("implementation_status") in {"implemented", "partially_implemented"}
    }
    executor_gap_clause_ids = sorted(implemented_or_partial - executable_clause_ids)
    planned_with_executor_clause_ids = sorted(
        clause_id
        for clause_id in executable_clause_ids
        if (matrix_by_id.get(clause_id) or {}).get("implementation_status") == "planned"
    )

    summary = {
        "executor_count": len(registry),
        "executable_clause_count": len(executable_clause_ids),
        "catalog_clause_count": len(catalog_ids),
        "implemented_or_partial_matrix_clause_count": len(implemented_or_partial),
        "implemented_or_partial_without_executor_count": len(executor_gap_clause_ids),
        "implemented_or_partial_without_executor_clause_ids": executor_gap_clause_ids,
        "planned_with_executor_clause_ids": planned_with_executor_clause_ids,
        "transitional_executor_clause_ids": sorted(transitional_clause_ids),
        "source_layer_counts": dict(source_counts),
        "current_method_counts": dict(method_counts),
        "multi_executor_clause_ids": sorted(
            clause_id for clause_id, count in clause_executor_counts.items() if count > 1
        ),
        "registry_note": (
            "This registry describes executable adapters currently wired into the audit engine path. "
            "It does not mean every official GIGW clause is fully implemented or finally judgeable."
        ),
    }
    return ExecutorRegistryValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        summary=summary,
        executors=[registration.to_dict() for registration in registry],
    )


EXECUTOR_RUNNERS = {
    "acquired_evidence": run_acquired_evidence_checks,
    "browser_evidence": run_browser_evidence_checks,
    "accessibility_engine": run_accessibility_engine_checks,
}
