from __future__ import annotations

from enum import StrEnum


class AuditMode(StrEnum):
    """Controls how policy-only requirements are interpreted."""

    READINESS = "readiness"
    OFFICIAL_PRE_AUDIT = "official_pre_audit"
    STAGING = "staging"


class AuditStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    PARTIAL = "partial"
    MANUAL = "manual"
    NOT_APPLICABLE = "not_applicable"
    NOT_CHECKED = "not_checked"
    ERROR = "error"


class Severity(StrEnum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    INFO = "info"


class Domain(StrEnum):
    QUALITY = "quality"
    ACCESSIBILITY = "accessibility"
    CYBERSECURITY = "cybersecurity"
    LIFECYCLE = "lifecycle"


class AutomationLevel(StrEnum):
    AUTOMATED = "automated"
    AI_ASSISTED = "ai_assisted"
    EXTERNAL_TOOL = "external_tool"
    MANUAL = "manual"
    BACKEND_AUDIT_REQUIRED = "backend_audit_required"
    NOT_PUBLICLY_VERIFIABLE = "not_publicly_verifiable"


class CheckMethod(StrEnum):
    CRAWLER = "crawler"
    RULE = "rule"
    BROWSER_AUTOMATION = "browser_automation"
    ACCESSIBILITY_ENGINE = "accessibility_engine"
    SECURITY_PASSIVE = "security_passive"
    RAG = "rag"
    NLP = "nlp"
    VLM = "vlm"
    LLM = "llm"
    MANUAL = "manual"
    BACKEND_AUDIT = "backend_audit"


class EvidenceType(StrEnum):
    HTML = "html"
    HTTP_HEADER = "http_header"
    URL = "url"
    LINK = "link"
    IMAGE = "image"
    TEXT = "text"
    SCREENSHOT = "screenshot"
    TOOL_RESULT = "tool_result"
    DOCUMENT = "document"
    MANUAL_NOTE = "manual_note"
