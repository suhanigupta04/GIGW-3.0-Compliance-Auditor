from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AIAuditTask:
    """A bounded model task for one official GIGW clause."""

    task_id: str
    clause_id: str
    domain: str
    title: str
    official_statement: str
    evaluator_action: str
    reference: str
    guideline_version: str
    catalog_record_hash: str | None
    official_clause_context: dict[str, Any]
    automation_context: dict[str, Any]
    retrieval_context: dict[str, Any]
    severity: str
    primary_method: str
    ai_roles: list[str]
    processing_layers: dict[str, Any]
    judgement_rubric: dict[str, Any]
    evidence_ids: list[str]
    evidence_items: list[dict[str, Any]]
    visual_inputs: list[dict[str, Any]]
    execution_allowed: bool
    final_judgement_allowed: bool
    allowed_final_statuses: list[str]
    allowed_output_statuses: list[str]
    confidence_ceiling: float
    ready_for_ai: bool
    blocked_reasons: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        required_fields = [
            "task_id",
            "clause_id",
            "status",
            "confidence",
            "reference",
            "evidence_ids",
            "reasoning_summary",
        ]
        if self.visual_inputs:
            required_fields.append("visual_input_ids")
        return {
            "task_id": self.task_id,
            "clause_id": self.clause_id,
            "domain": self.domain,
            "title": self.title,
            "official_statement": self.official_statement,
            "evaluator_action": self.evaluator_action,
            "reference": self.reference,
            "guideline_version": self.guideline_version,
            "catalog_record_hash": self.catalog_record_hash,
            "official_clause_context": self.official_clause_context,
            "automation_context": self.automation_context,
            "retrieval_context": self.retrieval_context,
            "severity": self.severity,
            "primary_method": self.primary_method,
            "ai_roles": self.ai_roles,
            "processing_layers": self.processing_layers,
            "judgement_rubric": self.judgement_rubric,
            "evidence_ids": self.evidence_ids,
            "evidence_items": self.evidence_items,
            "visual_inputs": self.visual_inputs,
            "execution_allowed": self.execution_allowed,
            "final_judgement_allowed": self.final_judgement_allowed,
            "allowed_final_statuses": self.allowed_final_statuses,
            "allowed_output_statuses": self.allowed_output_statuses,
            "confidence_ceiling": self.confidence_ceiling,
            "ready_for_ai": self.ready_for_ai,
            "blocked_reasons": self.blocked_reasons,
            "limitations": self.limitations,
            "output_contract": {
                "required_fields": required_fields,
                "status_policy": (
                    "Use pass/fail only when allowed_final_statuses permits it. "
                    "Use partial only for bounded observations. Use abstain when "
                    "the cited evidence is insufficient."
                ),
                "citation_policy": (
                    "Every non-abstain answer must cite evidence_ids from this task. "
                    "For visual tasks, every non-abstain answer must also cite "
                    "visual_input_ids from this task. The model must not cite URLs, "
                    "screenshots, or facts outside the provided evidence packet."
                ),
            },
        }


@dataclass(frozen=True)
class AITaskPlan:
    schema_version: str
    task_count: int
    ready_task_count: int
    blocked_task_count: int
    tasks: list[AIAuditTask]
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "task_count": self.task_count,
            "ready_task_count": self.ready_task_count,
            "blocked_task_count": self.blocked_task_count,
            "tasks": [task.to_dict() for task in self.tasks],
            "summary": self.summary,
        }


@dataclass(frozen=True)
class AIValidationResult:
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    normalized: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "normalized": self.normalized,
        }
