from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.core.enums import AuditMode
from app.knowledge.clauses_loader import get_clause_catalog


Status = Literal["pass", "fail", "partial", "manual"]
Severity = Literal["critical", "major", "minor"]
Domain = Literal["quality", "accessibility", "cybersecurity", "lifecycle"]


@dataclass
class Finding:
    clause_id: str
    domain: Domain
    title: str
    status: Status
    severity: Severity
    evidence: str
    fix: str
    automatable: bool
    reference: str = ""
    sub_check_id: str | None = None
    check_key: str | None = None
    method: str | None = None
    automation_level: str | None = None
    confidence: float | None = None
    audit_mode: str = AuditMode.READINESS.value
    manual_review_reason: str | None = None
    metadata: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        clause = get_clause_catalog().get(self.clause_id)
        if clause:
            self.method = self.method or clause.check_method.value
            self.automation_level = self.automation_level or clause.automation_level.value
        else:
            self.method = self.method or ("manual" if self.status == "manual" else "rule")
            self.automation_level = self.automation_level or ("manual" if not self.automatable else "automated")

        if self.confidence is None:
            self.confidence = 0.55 if self.status == "manual" else 0.9
        if self.status == "manual" and not self.manual_review_reason:
            self.manual_review_reason = self.evidence

    def to_dict(self) -> dict:
        return {
            "clause_id": self.clause_id,
            "sub_check_id": self.sub_check_id,
            "check_key": self.check_key,
            "domain": self.domain,
            "title": self.title,
            "status": self.status,
            "severity": self.severity,
            "evidence": self.evidence,
            "fix": self.fix,
            "automatable": self.automatable,
            "reference": self.reference,
            "method": self.method,
            "automation_level": self.automation_level,
            "confidence": self.confidence,
            "audit_mode": self.audit_mode,
            "manual_review_reason": self.manual_review_reason,
            "metadata": self.metadata,
        }
