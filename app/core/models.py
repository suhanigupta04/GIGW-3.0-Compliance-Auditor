from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.core.enums import (
    AuditMode,
    AuditStatus,
    AutomationLevel,
    CheckMethod,
    Domain,
    EvidenceType,
    Severity,
)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class Clause:
    clause_id: str
    domain: Domain
    guideline_number: str
    title: str
    statement: str
    benefit: str
    government_action: str
    developer_action: str
    evaluator_action: str
    automation_level: AutomationLevel
    severity: Severity
    check_method: CheckMethod
    gigw_reference: str
    wcag_reference: str | None = None
    source_url: str | None = None
    source_last_updated: str | None = None
    source_section: str | None = None
    source_line_start: int | None = None
    source_line_end: int | None = None
    source_text_hash: str | None = None
    catalog_record_hash: str | None = None
    guideline_version: str = "GIGW 3.0"
    applicability: list[str] = field(default_factory=lambda: ["website", "app"])
    tags: list[str] = field(default_factory=list)
    deprecated: bool = False
    replaced_by: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Clause":
        return cls(
            clause_id=data["clause_id"],
            domain=Domain(data["domain"]),
            guideline_number=str(data["guideline_number"]),
            title=data["title"],
            statement=data["statement"],
            benefit=data.get("benefit", ""),
            government_action=data.get("government_action", ""),
            developer_action=data.get("developer_action", ""),
            evaluator_action=data.get("evaluator_action", ""),
            automation_level=AutomationLevel(data["automation_level"]),
            severity=Severity(data["severity"]),
            check_method=CheckMethod(data["check_method"]),
            gigw_reference=data["gigw_reference"],
            wcag_reference=data.get("wcag_reference"),
            source_url=data.get("source_url"),
            source_last_updated=data.get("source_last_updated"),
            source_section=data.get("source_section"),
            source_line_start=data.get("source_line_start"),
            source_line_end=data.get("source_line_end"),
            source_text_hash=data.get("source_text_hash"),
            catalog_record_hash=data.get("catalog_record_hash"),
            guideline_version=data.get("guideline_version", "GIGW 3.0"),
            applicability=list(data.get("applicability", ["website", "app"])),
            tags=list(data.get("tags", [])),
            deprecated=bool(data.get("deprecated", False)),
            replaced_by=data.get("replaced_by"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "clause_id": self.clause_id,
            "domain": self.domain.value,
            "guideline_number": self.guideline_number,
            "title": self.title,
            "statement": self.statement,
            "benefit": self.benefit,
            "government_action": self.government_action,
            "developer_action": self.developer_action,
            "evaluator_action": self.evaluator_action,
            "automation_level": self.automation_level.value,
            "severity": self.severity.value,
            "check_method": self.check_method.value,
            "gigw_reference": self.gigw_reference,
            "wcag_reference": self.wcag_reference,
            "source_url": self.source_url,
            "source_last_updated": self.source_last_updated,
            "source_section": self.source_section,
            "source_line_start": self.source_line_start,
            "source_line_end": self.source_line_end,
            "source_text_hash": self.source_text_hash,
            "catalog_record_hash": self.catalog_record_hash,
            "guideline_version": self.guideline_version,
            "applicability": self.applicability,
            "tags": self.tags,
            "deprecated": self.deprecated,
            "replaced_by": self.replaced_by,
        }


@dataclass(frozen=True)
class Evidence:
    evidence_type: EvidenceType
    summary: str
    page_url: str | None = None
    selector: str | None = None
    excerpt: str | None = None
    value: str | int | float | bool | None = None
    source: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    evidence_id: str = field(default_factory=lambda: f"ev_{uuid4().hex[:12]}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "evidence_type": self.evidence_type.value,
            "summary": self.summary,
            "page_url": self.page_url,
            "selector": self.selector,
            "excerpt": self.excerpt,
            "value": self.value,
            "source": self.source,
            "metadata": self.metadata,
        }


@dataclass
class Finding:
    clause_id: str
    domain: Domain
    title: str
    status: AuditStatus
    severity: Severity
    evidence: list[Evidence]
    fix: str
    automation_level: AutomationLevel
    method: CheckMethod
    confidence: float
    reference: str
    audit_mode: AuditMode = AuditMode.READINESS
    manual_review_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    finding_id: str = field(default_factory=lambda: f"fd_{uuid4().hex[:12]}")

    @property
    def automatable(self) -> bool:
        return self.automation_level in {
            AutomationLevel.AUTOMATED,
            AutomationLevel.EXTERNAL_TOOL,
            AutomationLevel.AI_ASSISTED,
        }

    def to_dict(self) -> dict[str, Any]:
        evidence_summary = " ".join(item.summary for item in self.evidence).strip()
        return {
            "finding_id": self.finding_id,
            "clause_id": self.clause_id,
            "domain": self.domain.value,
            "title": self.title,
            "status": self.status.value,
            "severity": self.severity.value,
            "evidence": evidence_summary,
            "evidence_items": [item.to_dict() for item in self.evidence],
            "fix": self.fix,
            "automatable": self.automatable,
            "automation_level": self.automation_level.value,
            "method": self.method.value,
            "confidence": self.confidence,
            "reference": self.reference,
            "audit_mode": self.audit_mode.value,
            "manual_review_reason": self.manual_review_reason,
            "metadata": self.metadata,
        }


@dataclass
class PageSnapshot:
    requested_url: str
    final_url: str
    status: str
    captured_at: str = field(default_factory=_now_iso)
    http_status_code: int | None = None
    content_type: str | None = None
    signals: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "requested_url": self.requested_url,
            "final_url": self.final_url,
            "status": self.status,
            "captured_at": self.captured_at,
            "http_status_code": self.http_status_code,
            "content_type": self.content_type,
            "signals": self.signals,
        }


@dataclass
class AuditRun:
    audit_mode: AuditMode
    requested_url: str
    pages: list[PageSnapshot] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    started_at: str = field(default_factory=_now_iso)
    completed_at: str | None = None
    audit_id: str = field(default_factory=lambda: f"ar_{uuid4().hex[:12]}")

    def complete(self) -> None:
        self.completed_at = _now_iso()

    def to_dict(self) -> dict[str, Any]:
        return {
            "audit_id": self.audit_id,
            "audit_mode": self.audit_mode.value,
            "requested_url": self.requested_url,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "pages": [page.to_dict() for page in self.pages],
            "findings": [finding.to_dict() for finding in self.findings],
        }
