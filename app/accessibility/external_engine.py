from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.enums import Domain
from app.knowledge.clauses_loader import get_clause_catalog


WCAG_REFERENCE_PATTERN = re.compile(r"(?<!\d)([1-4]\.\d\.\d)(?!\d)")
AXE_WCAG_TAG_PATTERN = re.compile(r"^wcag(\d)(\d)(\d)$")
DEFAULT_MAX_RULES = 250
DEFAULT_MAX_NODES_PER_RULE = 25
DEFAULT_AXE_TAGS = ("wcag2a", "wcag2aa", "wcag21a", "wcag21aa")
DEFAULT_AXE_SOURCE_PATH = Path(__file__).resolve().parents[2] / "node_modules" / "axe-core" / "axe.min.js"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class ExternalAccessibilityRule:
    rule_id: str
    engine: str
    status: str
    impact: str | None
    title: str
    description: str | None
    help_url: str | None
    page_url: str | None
    wcag_success_criteria: list[str] = field(default_factory=list)
    related_gigw_clauses: list[str] = field(default_factory=list)
    nodes: list[dict[str, Any]] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "engine": self.engine,
            "status": self.status,
            "impact": self.impact,
            "title": self.title,
            "description": self.description,
            "help_url": self.help_url,
            "page_url": self.page_url,
            "wcag_success_criteria": self.wcag_success_criteria,
            "related_gigw_clauses": self.related_gigw_clauses,
            "nodes": self.nodes,
            "tags": self.tags,
            "raw": self.raw,
        }


@dataclass(frozen=True)
class AxeEngineConfig:
    enabled: bool = True
    source_path: Path | None = None
    run_only_tags: tuple[str, ...] = DEFAULT_AXE_TAGS
    max_rules: int = DEFAULT_MAX_RULES
    max_nodes_per_rule: int = DEFAULT_MAX_NODES_PER_RULE

    def __post_init__(self) -> None:
        if self.max_rules < 1:
            raise ValueError("max_rules must be at least 1.")
        if self.max_nodes_per_rule < 1:
            raise ValueError("max_nodes_per_rule must be at least 1.")
        if not self.run_only_tags:
            raise ValueError("run_only_tags must contain at least one WCAG tag.")

    def resolved_source_path(self) -> Path:
        return Path(self.source_path) if self.source_path else DEFAULT_AXE_SOURCE_PATH


def _wcag_reference_index() -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for clause in get_clause_catalog().by_domain(Domain.ACCESSIBILITY):
        wcag_reference = clause.wcag_reference or ""
        for match in WCAG_REFERENCE_PATTERN.findall(wcag_reference):
            index.setdefault(match, []).append(clause.clause_id)
    return index


def _wcag_from_axe_tag(tag: str) -> str | None:
    match = AXE_WCAG_TAG_PATTERN.match(str(tag).lower())
    if not match:
        return None
    return ".".join(match.groups())


def _extract_wcag_success_criteria(rule: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for tag in rule.get("tags") or []:
        wcag = _wcag_from_axe_tag(str(tag))
        if wcag:
            values.append(wcag)
    for value in (rule.get("help") or "", rule.get("description") or ""):
        values.extend(WCAG_REFERENCE_PATTERN.findall(str(value)))
    return sorted(set(values))


def _related_gigw_clauses(wcag_success_criteria: list[str]) -> list[str]:
    index = _wcag_reference_index()
    related: list[str] = []
    for wcag in wcag_success_criteria:
        related.extend(index.get(wcag, []))
    return sorted(set(related))


def _normalize_nodes(nodes: list[dict[str, Any]], max_nodes: int) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for node in nodes[:max_nodes]:
        if not isinstance(node, dict):
            continue
        target = node.get("target")
        normalized.append(
            {
                "target": target if isinstance(target, list) else ([target] if target else []),
                "html": node.get("html"),
                "failure_summary": node.get("failureSummary") or node.get("failure_summary"),
                "impact": node.get("impact"),
                "any": node.get("any") or [],
                "all": node.get("all") or [],
                "none": node.get("none") or [],
            }
        )
    return normalized


def _normalize_axe_rule(
    engine: str,
    page_url: str | None,
    status: str,
    rule: dict[str, Any],
    max_nodes_per_rule: int,
) -> ExternalAccessibilityRule:
    wcag_success_criteria = _extract_wcag_success_criteria(rule)
    return ExternalAccessibilityRule(
        rule_id=str(rule.get("id") or "unknown_rule"),
        engine=engine,
        status=status,
        impact=rule.get("impact"),
        title=str(rule.get("help") or rule.get("id") or "External accessibility rule"),
        description=rule.get("description"),
        help_url=rule.get("helpUrl") or rule.get("help_url"),
        page_url=page_url,
        wcag_success_criteria=wcag_success_criteria,
        related_gigw_clauses=_related_gigw_clauses(wcag_success_criteria),
        nodes=_normalize_nodes(list(rule.get("nodes") or []), max_nodes_per_rule),
        tags=[str(tag) for tag in (rule.get("tags") or [])],
        raw={
            "id": rule.get("id"),
            "impact": rule.get("impact"),
            "tags": rule.get("tags") or [],
            "node_count": len(rule.get("nodes") or []),
        },
    )


def normalize_axe_results(
    raw_results: dict[str, Any] | None,
    page_url: str | None = None,
    *,
    engine: str = "axe-core",
    max_rules: int = DEFAULT_MAX_RULES,
    max_nodes_per_rule: int = DEFAULT_MAX_NODES_PER_RULE,
) -> dict[str, Any]:
    """Normalize axe-core style JSON into bounded, GIGW-mapped evidence.

    This adapter intentionally preserves external rule IDs and WCAG tags. GIGW
    clause links are derived from the official local clause catalog, not from a
    hand-written shortcut table.
    """

    if not raw_results:
        return {
            "schema_version": "1.0",
            "engine": engine,
            "status": "not_available",
            "page_url": page_url,
            "generated_at": _now_iso(),
            "rules": [],
            "summary": {
                "rule_count": 0,
                "violation_count": 0,
                "incomplete_count": 0,
                "pass_count": 0,
                "related_clause_count": 0,
                "engine_note": "No external accessibility engine results were supplied.",
            },
        }

    source_groups = (
        ("violations", "violation"),
        ("incomplete", "incomplete"),
        ("passes", "pass"),
        ("inapplicable", "inapplicable"),
    )
    rules: list[dict[str, Any]] = []
    truncated = False
    for group_name, status in source_groups:
        for rule in raw_results.get(group_name) or []:
            if len(rules) >= max_rules:
                truncated = True
                break
            if isinstance(rule, dict):
                rules.append(
                    _normalize_axe_rule(
                        engine,
                        page_url or raw_results.get("url"),
                        status,
                        rule,
                        max_nodes_per_rule,
                    ).to_dict()
                )
        if truncated:
            break

    counts = Counter(rule["status"] for rule in rules)
    node_counts = Counter(
        {
            status: sum(
                int((rule.get("raw") or {}).get("node_count") or len(rule.get("nodes") or []))
                for rule in rules
                if rule.get("status") == status
            )
            for status in ("violation", "incomplete", "pass", "inapplicable")
        }
    )
    related_clause_ids = sorted(
        {
            clause_id
            for rule in rules
            for clause_id in rule.get("related_gigw_clauses") or []
        }
    )
    wcag_success_criteria = sorted(
        {
            wcag
            for rule in rules
            for wcag in rule.get("wcag_success_criteria") or []
        }
    )
    status = "fail" if counts.get("violation", 0) else "partial" if counts.get("incomplete", 0) else "pass"
    return {
        "schema_version": "1.0",
        "engine": engine,
        "engine_version": raw_results.get("testEngine", {}).get("version")
        if isinstance(raw_results.get("testEngine"), dict)
        else raw_results.get("engine_version"),
        "status": status,
        "page_url": page_url or raw_results.get("url"),
        "generated_at": _now_iso(),
        "raw_test_environment": raw_results.get("testEnvironment") or {},
        "rules": rules,
        "summary": {
            "rule_count": len(rules),
            "violation_count": counts.get("violation", 0),
            "violation_node_count": node_counts.get("violation", 0),
            "incomplete_count": counts.get("incomplete", 0),
            "incomplete_node_count": node_counts.get("incomplete", 0),
            "pass_count": counts.get("pass", 0),
            "pass_node_count": node_counts.get("pass", 0),
            "inapplicable_count": counts.get("inapplicable", 0),
            "truncated": truncated,
            "max_rules": max_rules,
            "max_nodes_per_rule": max_nodes_per_rule,
            "related_clause_count": len(related_clause_ids),
            "related_clause_ids": related_clause_ids,
            "wcag_success_criteria": wcag_success_criteria,
            "engine_note": (
                "External accessibility engine results are normalized as evidence. "
                "Clause findings still require GIGW-specific judgement policy and linked evidence review."
            ),
            "mapping_basis": (
                "axe-core WCAG tags are parsed into WCAG success criteria, then matched only "
                "to official GIGW accessibility catalog clauses declaring those WCAG references."
            ),
        },
    }


def run_axe_on_page(
    page: Any,
    page_url: str | None,
    config: AxeEngineConfig | None = None,
) -> dict[str, Any]:
    """Execute a locally installed axe-core script against an open Playwright page."""

    config = config or AxeEngineConfig()
    source_path = config.resolved_source_path()
    if not config.enabled:
        return {
            "schema_version": "1.0",
            "engine": "axe-core",
            "status": "disabled",
            "page_url": page_url,
            "generated_at": _now_iso(),
            "rules": [],
            "summary": {
                "rule_count": 0,
                "violation_count": 0,
                "incomplete_count": 0,
                "pass_count": 0,
                "related_clause_count": 0,
                "engine_note": "axe-core execution is disabled by configuration.",
            },
        }
    if not source_path.is_file():
        return {
            "schema_version": "1.0",
            "engine": "axe-core",
            "status": "unavailable",
            "page_url": page_url,
            "generated_at": _now_iso(),
            "rules": [],
            "summary": {
                "rule_count": 0,
                "violation_count": 0,
                "incomplete_count": 0,
                "pass_count": 0,
                "related_clause_count": 0,
                "source_path": str(source_path),
                "engine_note": (
                    "Local axe-core JavaScript was not found. Install axe-core under node_modules "
                    "or provide AxeEngineConfig.source_path."
                ),
            },
        }

    try:
        page.add_script_tag(path=str(source_path))
        raw_results = page.evaluate(
            """async (tags) => {
                if (!globalThis.axe || typeof globalThis.axe.run !== 'function') {
                    throw new Error('axe-core did not expose axe.run after script injection.');
                }
                return await globalThis.axe.run(document, {
                    runOnly: { type: 'tag', values: tags },
                    resultTypes: ['violations', 'incomplete', 'passes', 'inapplicable']
                });
            }""",
            list(config.run_only_tags),
        )
        return normalize_axe_results(
            raw_results,
            page_url,
            max_rules=config.max_rules,
            max_nodes_per_rule=config.max_nodes_per_rule,
        )
    except Exception as error:  # noqa: BLE001 - engine failure must remain page-level evidence.
        return {
            "schema_version": "1.0",
            "engine": "axe-core",
            "status": "failed",
            "page_url": page_url,
            "generated_at": _now_iso(),
            "rules": [],
            "error": str(error),
            "summary": {
                "rule_count": 0,
                "violation_count": 0,
                "incomplete_count": 0,
                "pass_count": 0,
                "related_clause_count": 0,
                "source_path": str(source_path),
                "engine_note": "axe-core execution failed; rendered evidence may still be usable.",
            },
        }


def summarize_external_accessibility_analyses(
    analyses: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    valid_analyses = [analysis for analysis in (analyses or []) if isinstance(analysis, dict)]
    if not valid_analyses:
        return {
            "status": "not_configured",
            "page_count": 0,
            "rule_count": 0,
            "violation_count": 0,
            "violation_node_count": 0,
            "incomplete_count": 0,
            "incomplete_node_count": 0,
            "pass_count": 0,
            "related_clause_count": 0,
            "engine_note": "No external accessibility engine results were attached.",
        }

    rule_count = 0
    violation_count = 0
    violation_node_count = 0
    incomplete_count = 0
    incomplete_node_count = 0
    pass_count = 0
    violation_pages: set[str] = set()
    incomplete_pages: set[str] = set()
    related_clause_ids: set[str] = set()
    status_counts = Counter()
    for analysis in valid_analyses:
        summary = analysis.get("summary") or {}
        rules = analysis.get("rules") or []
        derived_node_counts = Counter(
            {
                status: sum(
                    len(rule.get("nodes") or [])
                    for rule in rules
                    if isinstance(rule, dict) and rule.get("status") == status
                )
                for status in ("violation", "incomplete")
            }
        )
        rule_count += int(summary.get("rule_count") or 0)
        violation_count += int(summary.get("violation_count") or 0)
        violation_node_count += int(
            summary.get("violation_node_count", derived_node_counts["violation"]) or 0
        )
        incomplete_count += int(summary.get("incomplete_count") or 0)
        incomplete_node_count += int(
            summary.get("incomplete_node_count", derived_node_counts["incomplete"]) or 0
        )
        pass_count += int(summary.get("pass_count") or 0)
        page_url = analysis.get("page_url")
        if page_url and int(summary.get("violation_count") or 0):
            violation_pages.add(str(page_url))
        if page_url and int(summary.get("incomplete_count") or 0):
            incomplete_pages.add(str(page_url))
        status_counts[str(analysis.get("status") or "unknown")] += 1
        related_clause_ids.update(str(item) for item in summary.get("related_clause_ids") or [])

    completed_count = sum(status_counts.get(status, 0) for status in ("fail", "partial", "pass"))
    if violation_count:
        status = "fail"
    elif incomplete_count:
        status = "partial"
    elif completed_count:
        status = "pass"
    elif status_counts.get("failed", 0):
        status = "failed"
    else:
        status = "unavailable"
    return {
        "status": status,
        "page_count": len(valid_analyses),
        "completed_page_count": completed_count,
        "rule_count": rule_count,
        "violation_count": violation_count,
        "violation_node_count": violation_node_count,
        "violation_page_count": len(violation_pages),
        "incomplete_count": incomplete_count,
        "incomplete_node_count": incomplete_node_count,
        "incomplete_page_count": len(incomplete_pages),
        "pass_count": pass_count,
        "status_counts": dict(status_counts),
        "related_clause_count": len(related_clause_ids),
        "related_clause_ids": sorted(related_clause_ids),
        "engine_note": (
            "External accessibility engine output is supporting evidence. "
            "It should be combined with rendered evidence, deterministic checks and official GIGW clause policy."
        ),
        "mapping_basis": (
            "axe-core rule -> WCAG success criterion -> official GIGW accessibility clause "
            "whose catalog wcag_reference contains that criterion."
        ),
    }
