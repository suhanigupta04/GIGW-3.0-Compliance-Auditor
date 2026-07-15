"""Evidence-grounded AI audit contracts."""

from app.ai.adapters import (
    AbstainingAIAdapter,
    HttpJsonAIAdapter,
    OllamaJsonAIAdapter,
    OllamaVisionJsonAIAdapter,
    StaticCandidateAIAdapter,
)
from app.ai.benchmark import (
    AIBenchmarkResult,
    evaluate_benchmark_cases,
    evaluate_candidate_expectation,
    load_benchmark_cases,
    summarize_benchmark_results,
)
from app.ai.benchmark_contract import (
    BenchmarkCaseContractResult,
    validate_benchmark_case_contract,
    validate_benchmark_contract,
)
from app.ai.benchmark_coverage import (
    BenchmarkCoverageConfig,
    analyze_benchmark_coverage,
    evaluate_benchmark_coverage,
)
from app.ai.benchmark_gate import (
    BenchmarkGateConfig,
    BenchmarkGateResult,
    evaluate_benchmark_gate,
)
from app.ai.benchmark_metrics import build_benchmark_metrics
from app.ai.benchmark_provenance import build_benchmark_suite_provenance
from app.ai.benchmark_quality import (
    BenchmarkQualityConfig,
    analyze_benchmark_quality,
    evaluate_benchmark_quality,
)
from app.ai.benchmark_runner import run_adapter_benchmark
from app.ai.benchmark_seed import load_ai_task_plan, seed_benchmark_cases_from_task_plan
from app.ai.benchmark_suite import run_benchmark_suite
from app.ai.factory import build_ai_adapter_from_settings
from app.ai.grounding import build_ai_audit_tasks
from app.ai.layered import LayeredAIAdapter
from app.ai.local_nlp import (
    LocalNLPBoundedAdapter,
    LocalNLPProfileValidationResult,
    validate_local_nlp_profiles,
)
from app.ai.local_rag import LocalRAGBoundedAdapter
from app.ai.local_visual import LocalVisualEvidenceAdapter
from app.ai.prompting import build_model_request_payload
from app.ai.provenance import build_ai_task_provenance, stable_json_hash
from app.ai.retrieval import build_task_retrieval_context
from app.ai.response_schema import build_candidate_response_schema
from app.ai.runner import AIExecutionConfig, run_ai_task_plan
from app.ai.validator import candidate_to_finding, validate_ai_candidate

__all__ = [
    "AIExecutionConfig",
    "AbstainingAIAdapter",
    "AIBenchmarkResult",
    "BenchmarkCaseContractResult",
    "BenchmarkCoverageConfig",
    "BenchmarkGateConfig",
    "BenchmarkGateResult",
    "BenchmarkQualityConfig",
    "HttpJsonAIAdapter",
    "LayeredAIAdapter",
    "LocalNLPBoundedAdapter",
    "LocalNLPProfileValidationResult",
    "LocalRAGBoundedAdapter",
    "LocalVisualEvidenceAdapter",
    "OllamaJsonAIAdapter",
    "OllamaVisionJsonAIAdapter",
    "StaticCandidateAIAdapter",
    "analyze_benchmark_coverage",
    "analyze_benchmark_quality",
    "build_ai_adapter_from_settings",
    "build_ai_audit_tasks",
    "build_candidate_response_schema",
    "build_benchmark_metrics",
    "build_benchmark_suite_provenance",
    "build_model_request_payload",
    "build_ai_task_provenance",
    "build_task_retrieval_context",
    "candidate_to_finding",
    "evaluate_benchmark_cases",
    "evaluate_benchmark_coverage",
    "evaluate_benchmark_gate",
    "evaluate_benchmark_quality",
    "evaluate_candidate_expectation",
    "load_ai_task_plan",
    "load_benchmark_cases",
    "run_adapter_benchmark",
    "run_benchmark_suite",
    "run_ai_task_plan",
    "seed_benchmark_cases_from_task_plan",
    "stable_json_hash",
    "summarize_benchmark_results",
    "validate_ai_candidate",
    "validate_benchmark_case_contract",
    "validate_benchmark_contract",
    "validate_local_nlp_profiles",
]
