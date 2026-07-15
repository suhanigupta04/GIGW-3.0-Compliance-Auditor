from __future__ import annotations

from typing import Any

from app.ai.local_nlp import CLAUSE_PROFILES, ClauseNLPProfile
from app.ai.provenance import stable_json_hash
from app.knowledge.clauses_loader import get_clause_catalog


BENCHMARK_ID = "local_nlp_rag_reviewed_regression_v1"
REVIEWER_ID = "local_regression_fixture_review"


def _domain_for_clause(clause_id: str) -> str:
    return get_clause_catalog().require(clause_id).domain.value


def _task(
    clause_id: str,
    evidence_id: str,
    text: str,
    *,
    allowed_statuses: list[str] | None = None,
    allowed_final_statuses: list[str] | None = None,
    final_judgement_allowed: bool = False,
) -> dict[str, Any]:
    clause = get_clause_catalog().require(clause_id)
    statuses = allowed_statuses or ["partial", "abstain"]
    return {
        "task_id": f"benchmark:local_nlp:{clause_id}:{evidence_id}",
        "clause_id": clause_id,
        "domain": _domain_for_clause(clause_id),
        "title": clause.title,
        "severity": clause.severity.value,
        "primary_method": "nlp",
        "reference": clause.gigw_reference,
        "official_statement": clause.statement,
        "catalog_record_hash": clause.catalog_record_hash,
        "allowed_output_statuses": statuses,
        "allowed_final_statuses": allowed_final_statuses or [],
        "final_judgement_allowed": final_judgement_allowed,
        "execution_allowed": True,
        "confidence_ceiling": 0.6,
        "evidence_ids": [evidence_id],
        "evidence_items": [
            {
                "evidence_id": evidence_id,
                "evidence_type": "visible_text_signal",
                "source_layer": "reviewed_regression_fixture",
                "page_url": f"https://example.gov.in/{clause_id.lower()}/",
                "key": f"benchmark.{clause_id}.text",
                "summary": text,
                "value": text,
                "confidence": 1.0,
                "evidence_quality": "verified",
            }
        ],
        "ai_roles": ["rag_mapping", "nlp_judgement"],
        "limitations": ["Reviewed local regression fixture for deterministic RAG/NLP adapter behavior."],
    }


def _positive_text(clause_id: str, profile: ClauseNLPProfile) -> str:
    if profile.text_evidence_only:
        return (
            f"This reviewed public page text corpus for {clause_id} contains enough visible content "
            "for local language, spelling, grammar, Unicode and editorial-quality signal extraction."
        )
    if profile.issue_terms:
        issue = profile.issue_terms[0]
        return (
            f"The reviewed fixture intentionally contains the issue phrase '{issue}' so the local NLP "
            f"profile for {profile.label} can cite bounded textual evidence without final scoring."
        )
    groups = []
    for terms in profile.required_term_groups:
        groups.extend(terms[:2])
    return (
        f"Reviewed fixture for {profile.label}. The page contains public text signals: "
        + ", ".join(groups)
        + ". This content is long enough for deterministic local NLP evidence extraction."
    )


def _case(
    case_id: str,
    clause_id: str,
    text: str,
    *,
    expected_status: str = "partial",
    allowed_statuses: list[str] | None = None,
    allowed_final_statuses: list[str] | None = None,
    final_judgement_allowed: bool = False,
) -> dict[str, Any]:
    evidence_id = f"ev:{case_id}"
    task = _task(
        clause_id,
        evidence_id,
        text,
        allowed_statuses=allowed_statuses,
        allowed_final_statuses=allowed_final_statuses,
        final_judgement_allowed=final_judgement_allowed,
    )
    return {
        "case_id": case_id,
        "review_status": "reviewed",
        "task": task,
        "expectation": {
            "expected_valid": True,
            "expected_status": expected_status,
            "required_evidence_ids": [] if expected_status == "abstain" else [evidence_id],
            "max_confidence": 0.6,
            "reviewed_by": REVIEWER_ID,
        },
        "source": {
            "case_source_type": "reviewed_regression_fixture",
            "benchmark_id": BENCHMARK_ID,
            "task_hash": stable_json_hash(task),
        },
        "review": {
            "reviewed_by": REVIEWER_ID,
            "review_note": "Synthetic reviewed regression fixture for local deterministic RAG/NLP adapter behavior.",
        },
    }


def build_local_nlp_benchmark_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for clause_id, profile in sorted(CLAUSE_PROFILES.items()):
        cases.append(
            _case(
                f"reviewed:{BENCHMARK_ID}:{clause_id}:positive",
                clause_id,
                _positive_text(clause_id, profile),
            )
        )

    cases.extend(
        [
            _case(
                f"reviewed:{BENCHMARK_ID}:A30:final_fail_generic_link",
                "A30",
                "The page repeatedly uses the generic link text click here and read more without context.",
                expected_status="fail",
                allowed_statuses=["partial", "abstain", "fail"],
                allowed_final_statuses=["fail"],
                final_judgement_allowed=True,
            ),
            _case(
                f"reviewed:{BENCHMARK_ID}:A09:final_fail_colour_instruction",
                "A09",
                "The instruction says click the image and select the red button without naming the control.",
                expected_status="fail",
                allowed_statuses=["partial", "abstain", "fail"],
                allowed_final_statuses=["fail"],
                final_judgement_allowed=True,
            ),
            _case(
                f"reviewed:{BENCHMARK_ID}:Q09:abstain_no_match",
                "Q09",
                "Rainfall values, crop yield numbers, seasonal charts, and tabular measurements appear in this fixture without agency profile wording.",
                expected_status="abstain",
            ),
            _case(
                f"reviewed:{BENCHMARK_ID}:Q10:abstain_no_match",
                "Q10",
                "This fixture contains rainfall values, crop yield numbers, seasonal charts, and tabular measurements only.",
                expected_status="abstain",
            ),
            _case(
                f"reviewed:{BENCHMARK_ID}:L08:issue_partial",
                "L08",
                "The page banner states under construction and work in progress for this public service area.",
            ),
            _case(
                f"reviewed:{BENCHMARK_ID}:L10:unicode_partial",
                "L10",
                "The page provides Hindi and English language links with Unicode bilingual content and translated page text.",
            ),
        ]
    )
    return cases


def build_local_nlp_benchmark_payload() -> dict[str, Any]:
    cases = build_local_nlp_benchmark_cases()
    return {
        "schema_version": "1.0",
        "benchmark_id": BENCHMARK_ID,
        "benchmark_scope": "reviewed local deterministic RAG/NLP regression fixtures",
        "case_count": len(cases),
        "cases": cases,
        "review_status": "reviewed",
        "reviewed_by": REVIEWER_ID,
    }
