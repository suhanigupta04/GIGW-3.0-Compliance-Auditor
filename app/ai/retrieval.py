from __future__ import annotations

import re
from collections import Counter
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9]+")
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}


def _tokens(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, dict):
        return [token for item in value.values() for token in _tokens(item)]
    if isinstance(value, list):
        return [token for item in value for token in _tokens(item)]
    return [
        token
        for token in TOKEN_PATTERN.findall(str(value).casefold())
        if len(token) > 2 and token not in STOPWORDS
    ]


def _clause_text(clause: Any, matrix_entry: dict[str, Any] | None = None) -> dict[str, Any]:
    matrix_entry = matrix_entry or {}
    return {
        "title": clause.title,
        "statement": clause.statement,
        "benefit": clause.benefit,
        "government_action": clause.government_action,
        "developer_action": clause.developer_action,
        "evaluator_action": clause.evaluator_action,
        "automation_strategy": matrix_entry.get("automation_strategy"),
        "required_evidence": matrix_entry.get("required_evidence") or [],
        "evidence_channels": matrix_entry.get("evidence_channels") or [],
    }


def _matrix_by_clause(matrix: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(entry.get("clause_id")): entry
        for entry in matrix.get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }


def _retrieval_record(
    clause: Any,
    score: float,
    matched_terms: list[str],
    matrix_entry: dict[str, Any] | None,
) -> dict[str, Any]:
    matrix_entry = matrix_entry or {}
    return {
        "clause_id": clause.clause_id,
        "domain": clause.domain.value,
        "title": clause.title,
        "statement": clause.statement,
        "developer_action": clause.developer_action,
        "evaluator_action": clause.evaluator_action,
        "gigw_reference": clause.gigw_reference,
        "wcag_reference": clause.wcag_reference,
        "guideline_version": clause.guideline_version,
        "source_url": clause.source_url,
        "source_section": clause.source_section,
        "source_text_hash": clause.source_text_hash,
        "catalog_record_hash": clause.catalog_record_hash,
        "implementation_status": matrix_entry.get("implementation_status"),
        "primary_method": matrix_entry.get("primary_method"),
        "automation_strategy": matrix_entry.get("automation_strategy"),
        "retrieval_score": round(score, 4),
        "matched_terms": matched_terms[:20],
        "mapping_basis": "deterministic_catalog_token_overlap",
    }


def _task_query(task: dict[str, Any]) -> dict[str, Any]:
    evidence_text = [
        {
            "summary": item.get("summary"),
            "value": item.get("value"),
            "key": item.get("key"),
        }
        for item in task.get("evidence_items") or []
        if isinstance(item, dict)
    ]
    return {
        "title": task.get("title"),
        "official_statement": task.get("official_statement"),
        "evaluator_action": task.get("evaluator_action"),
        "official_clause_context": task.get("official_clause_context") or {},
        "automation_context": task.get("automation_context") or {},
        "evidence_text": evidence_text,
    }


def build_task_retrieval_context(
    task: dict[str, Any],
    *,
    top_k: int = 5,
    matrix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Retrieve official catalog context for an AI task without inventing text."""

    matrix = matrix or load_automation_matrix()
    matrix_by_id = _matrix_by_clause(matrix)
    catalog = get_clause_catalog()
    target_clause_id = str(task.get("clause_id") or "")
    target_clause = catalog.get(target_clause_id)
    query_counter = Counter(_tokens(_task_query(task)))
    scored: list[tuple[float, Any, list[str]]] = []

    for clause in catalog.all():
        clause_counter = Counter(_tokens(_clause_text(clause, matrix_by_id.get(clause.clause_id))))
        if not query_counter or not clause_counter:
            overlap = Counter()
            base_score = 0.0
        else:
            overlap = query_counter & clause_counter
            base_score = float(sum(overlap.values()))
        if clause.clause_id == target_clause_id:
            base_score += 1000.0
        elif target_clause and clause.domain == target_clause.domain:
            base_score += 0.25
        if base_score > 0:
            scored.append((base_score, clause, sorted(overlap)))

    scored.sort(key=lambda item: (-item[0], item[1].clause_id))
    target_record = (
        _retrieval_record(
            target_clause,
            1000.0,
            sorted(query_counter),
            matrix_by_id.get(target_clause_id),
        )
        if target_clause
        else None
    )
    related_records: list[dict[str, Any]] = []
    for score, clause, matched_terms in scored:
        if clause.clause_id == target_clause_id:
            continue
        related_records.append(
            _retrieval_record(
                clause,
                score,
                matched_terms,
                matrix_by_id.get(clause.clause_id),
            )
        )
        if len(related_records) >= max(top_k, 0):
            break

    return {
        "schema_version": "1.0",
        "target_clause_id": target_clause_id,
        "primary_clause": target_record,
        "related_clauses": related_records,
        "query_term_count": sum(query_counter.values()),
        "retrieval_policy": (
            "Related context is retrieved only from the official local GIGW catalog "
            "and automation matrix. It is supporting context and cannot override "
            "the target clause, execution plan, evidence IDs, or confidence ceiling."
        ),
    }
