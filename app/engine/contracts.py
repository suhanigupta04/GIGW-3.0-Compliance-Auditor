from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ExecutionDisposition(StrEnum):
    READY_FOR_CURRENT_CHECKER = "ready_for_current_checker"
    LIMITED_EVIDENCE = "limited_evidence"
    LIMITED_CHECKER_COVERAGE = "limited_checker_coverage"
    BLOCKED_CHECKER_NOT_IMPLEMENTED = "blocked_checker_not_implemented"
    BLOCKED_MISSING_EVIDENCE = "blocked_missing_evidence"
    BACKEND_EVIDENCE_REQUIRED = "backend_evidence_required"


@dataclass(frozen=True)
class ClauseExecutionPlan:
    clause_id: str
    domain: str
    title: str
    official_statement: str
    evaluator_action: str
    reference: str
    guideline_version: str
    catalog_record_hash: str | None
    implementation_status: str
    primary_method: str
    required_evidence_channels: list[str]
    collected_evidence_channels: list[str]
    missing_evidence_channels: list[str]
    evidence_ids: list[str]
    confidence_ceiling: float
    disposition: ExecutionDisposition
    execution_allowed: bool
    final_judgement_allowed: bool
    allowed_final_statuses: list[str]
    execution_reason: str
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "clause_id": self.clause_id,
            "domain": self.domain,
            "title": self.title,
            "official_statement": self.official_statement,
            "evaluator_action": self.evaluator_action,
            "reference": self.reference,
            "guideline_version": self.guideline_version,
            "catalog_record_hash": self.catalog_record_hash,
            "implementation_status": self.implementation_status,
            "primary_method": self.primary_method,
            "required_evidence_channels": self.required_evidence_channels,
            "collected_evidence_channels": self.collected_evidence_channels,
            "missing_evidence_channels": self.missing_evidence_channels,
            "evidence_ids": self.evidence_ids,
            "confidence_ceiling": self.confidence_ceiling,
            "disposition": self.disposition.value,
            "execution_allowed": self.execution_allowed,
            "final_judgement_allowed": self.final_judgement_allowed,
            "allowed_final_statuses": self.allowed_final_statuses,
            "execution_reason": self.execution_reason,
            "limitations": self.limitations,
        }


@dataclass(frozen=True)
class AuditExecutionPlan:
    schema_version: str
    clause_count: int
    clauses: list[ClauseExecutionPlan]
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "clause_count": self.clause_count,
            "clauses": [clause.to_dict() for clause in self.clauses],
            "summary": self.summary,
        }
