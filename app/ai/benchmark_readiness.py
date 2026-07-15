from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from app.ai.benchmark import load_benchmark_cases
from app.ai.benchmark_coverage import BenchmarkCoverageConfig, evaluate_benchmark_coverage
from app.ai.benchmark_gate import BenchmarkGateConfig, evaluate_benchmark_gate
from app.ai.benchmark_quality import BenchmarkQualityConfig, evaluate_benchmark_quality
from app.core.config import AppSettings, get_settings
from app.knowledge.automation_matrix import load_automation_matrix


@dataclass(frozen=True)
class AILayerReadinessPolicy:
    """Minimum proof required before an AI layer can be trusted for scoring."""

    layer_id: str
    required_methods: set[str] = field(default_factory=set)
    required_ai_roles: set[str] = field(default_factory=set)
    required_clause_ids: set[str] = field(default_factory=set)
    required_expected_statuses: set[str] = field(
        default_factory=lambda: {"abstain", "partial", "fail"}
    )
    min_total_cases: int = 1
    min_cases_per_clause: int | None = 1
    min_pass_rate: float = 1.0
    min_per_clause_pass_rate: float | None = 1.0
    require_all_reviewed: bool = True
    require_case_source: bool = True
    require_task_hash: bool = True
    require_expected_reviewer: bool = True
    allowed_source_types: set[str] = field(
        default_factory=lambda: {
            "real_public_site",
            "synthetic_fixture",
            "reviewed_regression_fixture",
            "audit_task_plan_seed",
        }
    )

    def coverage_config(self) -> BenchmarkCoverageConfig:
        return BenchmarkCoverageConfig(
            min_total_cases=self.min_total_cases,
            required_clause_ids=set(self.required_clause_ids),
            required_methods=set(self.required_methods),
            required_ai_roles=set(self.required_ai_roles),
            required_expected_statuses=set(self.required_expected_statuses),
            min_cases_per_clause=self.min_cases_per_clause,
            require_all_reviewed=self.require_all_reviewed,
        )

    def quality_config(self) -> BenchmarkQualityConfig:
        return BenchmarkQualityConfig(
            require_case_source=self.require_case_source,
            require_task_hash=self.require_task_hash,
            require_expected_reviewer=self.require_expected_reviewer,
            allowed_source_types=set(self.allowed_source_types),
            min_reviewed_case_ratio=1.0 if self.require_all_reviewed else 0.0,
        )

    def gate_config(self) -> BenchmarkGateConfig:
        return BenchmarkGateConfig(
            min_pass_rate=self.min_pass_rate,
            max_failed_cases=0,
            max_adapter_errors=0,
            max_validation_errors=0,
            max_evidence_citation_errors=0,
            max_status_errors=0,
            min_per_clause_pass_rate=self.min_per_clause_pass_rate,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_id": self.layer_id,
            "required_methods": sorted(self.required_methods),
            "required_ai_roles": sorted(self.required_ai_roles),
            "required_clause_ids": sorted(self.required_clause_ids),
            "required_expected_statuses": sorted(self.required_expected_statuses),
            "min_total_cases": self.min_total_cases,
            "min_cases_per_clause": self.min_cases_per_clause,
            "min_pass_rate": self.min_pass_rate,
            "min_per_clause_pass_rate": self.min_per_clause_pass_rate,
            "require_all_reviewed": self.require_all_reviewed,
            "require_case_source": self.require_case_source,
            "require_task_hash": self.require_task_hash,
            "require_expected_reviewer": self.require_expected_reviewer,
            "allowed_source_types": sorted(self.allowed_source_types),
        }


def _flatten_violations(prefix: str, violations: list[str]) -> list[str]:
    return [f"{prefix}: {violation}" for violation in violations]


def _gate_config_dict(config: BenchmarkGateConfig) -> dict[str, Any]:
    return {
        "min_pass_rate": config.min_pass_rate,
        "max_failed_cases": config.max_failed_cases,
        "max_adapter_errors": config.max_adapter_errors,
        "max_validation_errors": config.max_validation_errors,
        "max_evidence_citation_errors": config.max_evidence_citation_errors,
        "max_status_errors": config.max_status_errors,
        "min_per_clause_pass_rate": config.min_per_clause_pass_rate,
    }


def evaluate_ai_layer_readiness(
    cases: list[dict[str, Any]],
    adapter_report: dict[str, Any] | None,
    policy: AILayerReadinessPolicy,
) -> dict[str, Any]:
    """Evaluate whether a benchmark corpus and adapter report satisfy a layer policy."""

    coverage = evaluate_benchmark_coverage(cases, policy.coverage_config())
    quality = evaluate_benchmark_quality(cases, policy.quality_config())
    if adapter_report is None:
        gate = {
            "passed": False,
            "violations": ["adapter benchmark report is required"],
            "config": _gate_config_dict(policy.gate_config()),
        }
    else:
        gate_result = evaluate_benchmark_gate(adapter_report, policy.gate_config())
        gate = gate_result.to_dict()

    violations = [
        *_flatten_violations("coverage", coverage["violations"]),
        *_flatten_violations("quality", quality["violations"]),
        *_flatten_violations("adapter_gate", gate["violations"]),
    ]
    return {
        "schema_version": "1.0",
        "layer_id": policy.layer_id,
        "ready_for_scoring": not violations,
        "violations": violations,
        "policy": policy.to_dict(),
        "coverage": coverage,
        "quality": quality,
        "adapter_gate": gate,
        "readiness_note": (
            "AI layer readiness is a release gate. Passing it means the benchmark "
            "corpus, review provenance, and adapter output quality satisfy this "
            "policy; it does not by itself create audit findings."
        ),
    }


def _clause_ids_for_method(matrix: dict[str, Any], method: str) -> set[str]:
    return {
        str(entry.get("clause_id"))
        for entry in matrix.get("entries") or []
        if isinstance(entry, dict)
        and entry.get("clause_id")
        and entry.get("primary_method") == method
    }


def build_default_ai_layer_readiness_policies(
    matrix: dict[str, Any] | None = None,
) -> dict[str, AILayerReadinessPolicy]:
    """Build strict default readiness policies from the automation matrix."""

    matrix = matrix or load_automation_matrix()
    return {
        "rag_mapping": AILayerReadinessPolicy(
            layer_id="rag_mapping",
            required_ai_roles={"rag_mapping"},
            min_total_cases=10,
            min_cases_per_clause=None,
            min_per_clause_pass_rate=None,
        ),
        "nlp_judgement": AILayerReadinessPolicy(
            layer_id="nlp_judgement",
            required_methods={"nlp"},
            required_ai_roles={"nlp_judgement"},
            required_clause_ids=_clause_ids_for_method(matrix, "nlp"),
            min_total_cases=max(1, len(_clause_ids_for_method(matrix, "nlp"))),
        ),
        "vlm_judgement": AILayerReadinessPolicy(
            layer_id="vlm_judgement",
            required_methods={"vlm"},
            required_ai_roles={"vlm_judgement"},
            required_clause_ids=_clause_ids_for_method(matrix, "vlm"),
            min_total_cases=max(1, len(_clause_ids_for_method(matrix, "vlm"))),
        ),
        "browser_judgement": AILayerReadinessPolicy(
            layer_id="browser_judgement",
            required_methods={"browser_automation"},
            required_ai_roles={"browser_judgement"},
            required_clause_ids=_clause_ids_for_method(matrix, "browser_automation"),
            min_total_cases=max(1, len(_clause_ids_for_method(matrix, "browser_automation"))),
        ),
        "accessibility_mapping": AILayerReadinessPolicy(
            layer_id="accessibility_mapping",
            required_methods={"accessibility_engine"},
            required_ai_roles={"accessibility_mapping"},
            required_clause_ids=_clause_ids_for_method(matrix, "accessibility_engine"),
            min_total_cases=max(1, len(_clause_ids_for_method(matrix, "accessibility_engine"))),
        ),
        "document_judgement": AILayerReadinessPolicy(
            layer_id="document_judgement",
            required_methods={"backend_audit"},
            required_ai_roles={"document_judgement"},
            required_clause_ids=_clause_ids_for_method(matrix, "backend_audit"),
            min_total_cases=max(1, len(_clause_ids_for_method(matrix, "backend_audit"))),
        ),
    }


def evaluate_default_ai_layer_readiness(
    cases: list[dict[str, Any]],
    adapter_reports_by_layer: dict[str, dict[str, Any] | None],
    matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate all default AI readiness policies against available reports."""

    policies = build_default_ai_layer_readiness_policies(matrix)
    layers = {
        layer_id: evaluate_ai_layer_readiness(
            cases,
            adapter_reports_by_layer.get(layer_id),
            policy,
        )
        for layer_id, policy in policies.items()
    }
    return {
        "schema_version": "1.0",
        "ready_for_scoring": all(layer["ready_for_scoring"] for layer in layers.values()),
        "layers": layers,
        "summary": {
            "layer_count": len(layers),
            "ready_layer_count": sum(
                1 for layer in layers.values() if layer["ready_for_scoring"]
            ),
            "blocked_layer_ids": [
                layer_id
                for layer_id, layer in layers.items()
                if not layer["ready_for_scoring"]
            ],
        },
    }


def _load_json_object(path: str | Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object.")
    return payload


def _load_layer_readiness_report(path: str | Path) -> dict[str, Any]:
    payload = _load_json_object(path)
    if payload is None:
        raise ValueError(f"{path} did not contain a JSON object.")
    layers = payload.get("layers")
    if not isinstance(layers, dict):
        raise ValueError("AI layer readiness report must contain a layers object.")
    normalized = dict(payload)
    normalized.setdefault(
        "ready_for_scoring",
        bool(payload.get("ready_for_full_ai_scoring")),
    )
    summary = dict(normalized.get("summary") or {})
    if "blocked_layer_ids" not in summary:
        summary["blocked_layer_ids"] = [
            layer_id
            for layer_id, layer in layers.items()
            if isinstance(layer, dict) and not layer.get("ready_for_scoring")
        ]
    if "ready_layer_count" not in summary:
        summary["ready_layer_count"] = sum(
            1
            for layer in layers.values()
            if isinstance(layer, dict) and layer.get("ready_for_scoring")
        )
    summary.setdefault("layer_count", len(layers))
    normalized["summary"] = summary
    return normalized


def evaluate_default_ai_layer_readiness_from_files(
    benchmark_file: str | Path,
    *,
    adapter_report_path: str | Path | None = None,
    rag_report_path: str | Path | None = None,
    nlp_report_path: str | Path | None = None,
    vlm_report_path: str | Path | None = None,
    browser_report_path: str | Path | None = None,
    accessibility_report_path: str | Path | None = None,
    document_report_path: str | Path | None = None,
    matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate default AI layer readiness from reviewed benchmark artifacts."""

    cases = load_benchmark_cases(
        benchmark_file,
        require_reviewed=False,
        require_candidate=False,
    )
    common_report = _load_json_object(adapter_report_path)
    return evaluate_default_ai_layer_readiness(
        cases,
        {
            "rag_mapping": _load_json_object(rag_report_path) or common_report,
            "nlp_judgement": _load_json_object(nlp_report_path) or common_report,
            "vlm_judgement": _load_json_object(vlm_report_path) or common_report,
            "browser_judgement": _load_json_object(browser_report_path) or common_report,
            "accessibility_mapping": _load_json_object(accessibility_report_path) or common_report,
            "document_judgement": _load_json_object(document_report_path) or common_report,
        },
        matrix=matrix,
    )


def load_configured_ai_layer_readiness(
    settings: AppSettings | None = None,
) -> dict[str, Any] | None:
    """Load configured benchmark readiness artifacts, failing closed on errors."""

    settings = settings or get_settings()
    if settings.ai_layer_readiness_report_path:
        try:
            return _load_layer_readiness_report(settings.ai_layer_readiness_report_path)
        except Exception as error:
            return {
                "schema_version": "1.0",
                "ready_for_scoring": False,
                "load_error": str(error),
                "layers": {},
                "summary": {
                    "layer_count": 0,
                    "ready_layer_count": 0,
                    "blocked_layer_ids": [
                        "rag_mapping",
                        "nlp_judgement",
                        "vlm_judgement",
                        "browser_judgement",
                        "accessibility_mapping",
                        "document_judgement",
                    ],
                },
            }
    default_readiness_report = settings.data_dir / "benchmarks" / "model_layer_readiness_summary.json"
    if default_readiness_report.is_file():
        try:
            report = _load_layer_readiness_report(default_readiness_report)
            report["source"] = "default_local_model_layer_readiness_report"
            report["source_path"] = str(default_readiness_report)
            return report
        except Exception as error:
            return {
                "schema_version": "1.0",
                "ready_for_scoring": False,
                "load_error": str(error),
                "source": "default_local_model_layer_readiness_report",
                "source_path": str(default_readiness_report),
                "layers": {},
                "summary": {
                    "layer_count": 0,
                    "ready_layer_count": 0,
                    "blocked_layer_ids": [
                        "rag_mapping",
                        "nlp_judgement",
                        "vlm_judgement",
                        "browser_judgement",
                        "accessibility_mapping",
                        "document_judgement",
                    ],
                },
            }
    if not settings.ai_benchmark_file:
        return None
    try:
        return evaluate_default_ai_layer_readiness_from_files(
            settings.ai_benchmark_file,
            adapter_report_path=settings.ai_adapter_report_path,
            rag_report_path=settings.ai_rag_report_path,
            nlp_report_path=settings.ai_nlp_report_path,
            vlm_report_path=settings.ai_vlm_report_path,
            browser_report_path=settings.ai_browser_report_path,
            accessibility_report_path=settings.ai_accessibility_report_path,
            document_report_path=settings.ai_document_report_path,
        )
    except Exception as error:
        return {
            "schema_version": "1.0",
            "ready_for_scoring": False,
            "load_error": str(error),
            "layers": {},
            "summary": {
                "layer_count": 0,
                "ready_layer_count": 0,
                "blocked_layer_ids": [
                    "rag_mapping",
                    "nlp_judgement",
                    "vlm_judgement",
                    "browser_judgement",
                    "accessibility_mapping",
                    "document_judgement",
                ],
            },
        }


def _task_layer_ids(task: dict[str, Any]) -> list[str]:
    roles = {str(role) for role in task.get("ai_roles") or []}
    method = str(task.get("primary_method") or "").lower()
    processing_layers = task.get("processing_layers") or {}
    judgement = processing_layers.get("judgement") or {}
    judgement_layer = str(judgement.get("layer") or "").lower()
    retrieval = processing_layers.get("retrieval_grounding") or {}

    if retrieval.get("enabled"):
        roles.add("rag_mapping")
    if method == "nlp" or judgement_layer == "nlp":
        roles.add("nlp_judgement")
    if method == "vlm" or judgement_layer == "vlm":
        roles.add("vlm_judgement")
    if method == "browser_automation" or judgement_layer == "browser_automation":
        roles.add("browser_judgement")
    if method == "accessibility_engine" or judgement_layer == "accessibility_engine":
        roles.add("accessibility_mapping")
    if method == "backend_audit" or judgement_layer == "backend_audit":
        roles.add("document_judgement")

    layer_ids: list[str] = []
    for layer_id in (
        "rag_mapping",
        "nlp_judgement",
        "vlm_judgement",
        "browser_judgement",
        "accessibility_mapping",
        "document_judgement",
    ):
        if layer_id in roles:
            layer_ids.append(layer_id)
    return layer_ids


def _task_id_from_execution_item(item: dict[str, Any]) -> str:
    metadata = item.get("metadata") or {}
    return str(
        item.get("task_id")
        or metadata.get("ai_task_id")
        or metadata.get("task_id")
        or ""
    )


def build_runtime_ai_layer_status(
    ai_task_plan: dict[str, Any],
    ai_execution: dict[str, Any] | None = None,
    matrix: dict[str, Any] | None = None,
    benchmark_readiness: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarise runtime AI layer state without claiming benchmark readiness.

    This is intentionally separate from ``evaluate_ai_layer_readiness``. Audit
    runs can produce RAG/NLP/VLM task packets before a reviewed benchmark corpus
    and adapter report have been attached. Those tasks are useful for evidence
    processing, but they must not be treated as scoring-ready model judgements.
    """

    policies = build_default_ai_layer_readiness_policies(matrix)
    benchmark_readiness = benchmark_readiness or None
    benchmark_layers = (
        benchmark_readiness.get("layers") if isinstance(benchmark_readiness, dict) else {}
    ) or {}
    benchmark_attached = bool(benchmark_readiness)
    readiness_load_error = (
        str(benchmark_readiness.get("load_error"))
        if isinstance(benchmark_readiness, dict) and benchmark_readiness.get("load_error")
        else None
    )
    tasks = [
        task
        for task in ai_task_plan.get("tasks") or []
        if isinstance(task, dict)
    ]
    ai_execution = ai_execution or {}
    task_layers_by_id: dict[str, list[str]] = {}
    layer_task_counts: dict[str, Counter[str]] = defaultdict(Counter)

    for task in tasks:
        task_id = str(task.get("task_id") or "")
        layer_ids = _task_layer_ids(task)
        if task_id:
            task_layers_by_id[task_id] = layer_ids
        for layer_id in layer_ids:
            layer_task_counts[layer_id]["task_count"] += 1
            if task.get("ready_for_ai"):
                layer_task_counts[layer_id]["ready_task_count"] += 1
            else:
                layer_task_counts[layer_id]["blocked_task_count"] += 1

    layer_execution_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for field_name, count_key in (
        ("accepted_findings", "accepted_finding_count"),
        ("abstentions", "abstention_count"),
        ("rejected_outputs", "rejected_output_count"),
        ("skipped_tasks", "skipped_task_count"),
    ):
        for item in ai_execution.get(field_name) or []:
            if not isinstance(item, dict):
                continue
            task_id = _task_id_from_execution_item(item)
            for layer_id in task_layers_by_id.get(task_id, []):
                layer_execution_counts[layer_id][count_key] += 1

    layers: dict[str, dict[str, Any]] = {}
    for layer_id, policy in policies.items():
        task_counts = layer_task_counts[layer_id]
        execution_counts = layer_execution_counts[layer_id]
        layer_benchmark = benchmark_layers.get(layer_id) if isinstance(benchmark_layers, dict) else None
        benchmark_ready = bool(
            isinstance(layer_benchmark, dict)
            and layer_benchmark.get("ready_for_scoring")
            and not readiness_load_error
        )
        if benchmark_attached:
            blocking_reasons = list((layer_benchmark or {}).get("violations") or [])
            if readiness_load_error:
                blocking_reasons.append(f"readiness_artifact_error: {readiness_load_error}")
            if not layer_benchmark:
                blocking_reasons.append("layer_readiness_result_missing")
            if not blocking_reasons and not benchmark_ready:
                blocking_reasons.append("benchmark_readiness_gate_not_passed")
        else:
            blocking_reasons = [
                "reviewed_benchmark_corpus_not_attached",
                "adapter_benchmark_report_not_attached",
            ]
        if task_counts["task_count"] == 0 and not benchmark_ready:
            blocking_reasons.append("no_runtime_tasks_for_layer")

        layers[layer_id] = {
            "schema_version": "1.0",
            "layer_id": layer_id,
            "ready_for_scoring": benchmark_ready,
            "scoring_ready": benchmark_ready,
            "benchmark_attached": benchmark_attached,
            "runtime_status": (
                "benchmark_ready"
                if benchmark_ready
                else "benchmark_attached_but_blocked"
                if benchmark_attached
                else "tasks_generated_but_unbenchmarked"
                if task_counts["task_count"]
                else "no_runtime_tasks_generated"
            ),
            "task_count": task_counts["task_count"],
            "ready_task_count": task_counts["ready_task_count"],
            "blocked_task_count": task_counts["blocked_task_count"],
            "accepted_finding_count": execution_counts["accepted_finding_count"],
            "abstention_count": execution_counts["abstention_count"],
            "rejected_output_count": execution_counts["rejected_output_count"],
            "skipped_task_count": execution_counts["skipped_task_count"],
            "required_clause_count": len(policy.required_clause_ids),
            "required_clause_ids": sorted(policy.required_clause_ids),
            "blocking_reasons": blocking_reasons,
            "policy": policy.to_dict(),
            "benchmark_readiness": layer_benchmark,
        }

    ready_layer_count = sum(1 for layer in layers.values() if layer["ready_for_scoring"])
    blocked_layer_ids = [
        layer_id for layer_id, layer in layers.items() if not layer["ready_for_scoring"]
    ]
    return {
        "schema_version": "1.0",
        "benchmark_readiness_attached": benchmark_attached,
        "ready_for_scoring": ready_layer_count == len(layers),
        "readiness_artifact_error": readiness_load_error,
        "layers": layers,
        "summary": {
            "layer_count": len(layers),
            "ready_layer_count": ready_layer_count,
            "scoring_ready_layer_count": ready_layer_count,
            "blocked_layer_ids": blocked_layer_ids,
            "task_count": sum(layer["task_count"] for layer in layers.values()),
            "ready_task_count": sum(layer["ready_task_count"] for layer in layers.values()),
            "blocked_task_count": sum(
                layer["blocked_task_count"] for layer in layers.values()
            ),
            "accepted_finding_count": sum(
                layer["accepted_finding_count"] for layer in layers.values()
            ),
            "abstention_count": sum(layer["abstention_count"] for layer in layers.values()),
            "rejected_output_count": sum(
                layer["rejected_output_count"] for layer in layers.values()
            ),
            "skipped_task_count": sum(
                layer["skipped_task_count"] for layer in layers.values()
            ),
            "readiness_note": (
                "Runtime AI tasks are present. AI layers may contribute to scoring "
                "only when their reviewed benchmark corpus and adapter benchmark "
                "report pass the readiness gate."
                if benchmark_attached
                else "Runtime AI tasks are present, but RAG/NLP/VLM layers remain "
                "outside compliance scoring until a reviewed benchmark corpus "
                "and adapter benchmark report pass the readiness gate."
            ),
        },
    }
