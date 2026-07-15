from __future__ import annotations

import pytest

from app.ai.local_nlp import (
    ClauseNLPProfile,
    LocalNLPBoundedAdapter,
    validate_local_nlp_profiles,
)
from app.ai.runner import run_ai_task_plan
from app.ai.validator import validate_ai_candidate


def _task(**overrides: object) -> dict:
    task = {
        "task_id": "ai_task_q09",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "Homepage title",
        "official_statement": "Official statement fixture.",
        "evaluator_action": "Evaluator action fixture.",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "guideline_version": "GIGW 3.0",
        "catalog_record_hash": "hash-q09",
        "severity": "medium",
        "primary_method": "nlp",
        "ai_roles": ["nlp_judgement"],
        "evidence_ids": ["ev:title", "ev:body"],
        "evidence_items": [
            {
                "evidence_id": "ev:title",
                "evidence_type": "page_title",
                "source_layer": "html",
                "page_url": "https://example.gov.in/",
                "key": "title",
                "summary": "Homepage title text.",
                "value": "About Us - Department of Citizen Services official portal",
                "evidence_quality": "verified",
            },
            {
                "evidence_id": "ev:body",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/",
                "key": "visible_text_sample",
                "summary": "Visible text sample from the homepage.",
                "value": "The About Us section describes citizen services, schemes, mission, vision, functions, grievance redressal, and latest department updates.",
                "evidence_quality": "verified",
            },
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": False,
        "allowed_final_statuses": [],
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.7,
        "ready_for_ai": True,
        "blocked_reasons": [],
        "limitations": [],
    }
    task.update(overrides)
    return task


def test_local_nlp_adapter_emits_valid_bounded_candidate() -> None:
    task = _task()
    candidate = LocalNLPBoundedAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "partial"
    assert candidate["confidence"] <= task["confidence_ceiling"]
    assert candidate["evidence_ids"] == ["ev:title", "ev:body"]
    assert "not a final compliance judgement" in candidate["reasoning_summary"]
    assert validation.valid is True


def test_local_nlp_adapter_abstains_without_textual_evidence() -> None:
    task = _task(evidence_items=[], evidence_ids=[])
    candidate = LocalNLPBoundedAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "abstain"
    assert candidate["evidence_ids"] == []
    assert validation.valid is True


def test_local_nlp_adapter_abstains_for_non_nlp_task() -> None:
    task = _task(primary_method="vlm", ai_roles=["vlm_judgement"])
    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "abstain"
    assert "not an NLP" in candidate["reasoning_summary"]


def test_local_nlp_adapter_integrates_with_ai_runner() -> None:
    task = _task()
    plan = {
        "schema_version": "1.0",
        "task_count": 1,
        "ready_task_count": 1,
        "blocked_task_count": 0,
        "tasks": [task],
        "summary": {},
    }

    result = run_ai_task_plan(plan, LocalNLPBoundedAdapter())

    assert result["adapter_id"] == "local_nlp/bounded_text_signal"
    assert result["summary"]["accepted_finding_count"] == 1
    assert result["accepted_findings"][0]["automation_level"] == "ai_assisted"
    assert result["accepted_findings"][0]["method"] == "nlp"


def test_local_nlp_adapter_abstains_when_profile_terms_do_not_match() -> None:
    task = _task(
        evidence_items=[
            {
                "evidence_id": "ev:title",
                "evidence_type": "page_title",
                "source_layer": "html",
                "page_url": "https://example.gov.in/",
                "key": "title",
                "summary": "Generic homepage text.",
                "value": "Welcome to the public portal. Latest updates are available.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:title"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "abstain"
    assert "did not satisfy the local NLP profile" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_contact_profile() -> None:
    task = _task(
        clause_id="Q10",
        reference="GIGW 3.0 Quality Guideline 10",
        evidence_items=[
            {
                "evidence_id": "ev:contact",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/contact",
                "key": "visible_text_sample",
                "summary": "Contact Us page text.",
                "value": "Contact Us directory includes office address, phone number, email address, and public dealing timing.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:contact"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert candidate["evidence_ids"] == ["ev:contact"]
    assert "Contact Us details" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_download_metadata_profile() -> None:
    task = _task(
        clause_id="Q06",
        reference="GIGW 3.0 Quality Guideline 6",
        evidence_items=[
            {
                "evidence_id": "ev:download",
                "evidence_type": "document_link_text",
                "source_layer": "document_inventory",
                "page_url": "https://example.gov.in/forms",
                "key": "downloadable_material",
                "summary": "Download form metadata.",
                "value": "Download application form PDF, size 2 MB. Open with any PDF viewer.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:download"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "downloadable material metadata" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_reproduced_source_attribution_profile() -> None:
    task = _task(
        clause_id="Q03",
        reference="GIGW 3.0 Quality Guideline 3",
        evidence_items=[
            {
                "evidence_id": "ev:source",
                "evidence_type": "document_text_sample",
                "source_layer": "document_extractor",
                "page_url": "https://example.gov.in/reports",
                "key": "document_text.doc_report",
                "summary": "Extracted text from annual report.",
                "value": "Annual report publication. Source: National Data Portal. Reproduced data used with attribution.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:source"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "source attribution for reproduced material" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_notice_attribute_profile() -> None:
    task = _task(
        clause_id="Q07",
        reference="GIGW 3.0 Quality Guideline 7",
        evidence_items=[
            {
                "evidence_id": "ev:notice",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/recruitment",
                "key": "notice_text",
                "summary": "Recruitment notice attributes.",
                "value": "Recruitment notice title, eligibility, procedure to apply, and last date validity are listed.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:notice"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "scheme/service/notice required attributes" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_under_construction_profile() -> None:
    task = _task(
        clause_id="L08",
        reference="GIGW 3.0 Lifecycle Guideline 8",
        evidence_items=[
            {
                "evidence_id": "ev:placeholder",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/new-section",
                "key": "visible_text_sample",
                "summary": "Placeholder page text.",
                "value": "This page is under construction and content awaited. Please visit again later.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:placeholder"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "under-construction page indicators" in candidate["reasoning_summary"]
    assert "under construction" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_help_section_profile() -> None:
    task = _task(
        clause_id="Q14",
        reference="GIGW 3.0 Quality Guideline 14",
        evidence_items=[
            {
                "evidence_id": "ev:help",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/help",
                "key": "visible_text_sample",
                "summary": "Help page navigation text.",
                "value": "The footer navigation links to a Help section, FAQ page, and citizen support assistance page.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:help"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "Help section linkage" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_minimum_content_profile() -> None:
    task = _task(
        clause_id="Q18",
        reference="GIGW 3.0 Quality Guideline 18",
        evidence_items=[
            {
                "evidence_id": "ev:minimum_content",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/",
                "key": "visible_text_sample",
                "summary": "Homepage public content summary.",
                "value": "Homepage links include About, Contact, services, schemes, forms, feedback, and sitemap for citizens of the department.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:minimum_content"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "minimum homepage/subpage content signals" in candidate["reasoning_summary"]


def test_local_nlp_adapter_matches_social_media_profile() -> None:
    task = _task(
        clause_id="Q24",
        reference="GIGW 3.0 Quality Guideline 24",
        evidence_items=[
            {
                "evidence_id": "ev:social",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/",
                "key": "footer_links",
                "summary": "Footer social profile links.",
                "value": "Official social media profiles are linked in the footer, including Facebook, YouTube channel, and Twitter/X handle.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:social"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "social media presence signals" in candidate["reasoning_summary"]


@pytest.mark.parametrize(
    ("clause_id", "reference", "value", "expected_label"),
    [
        (
            "Q25",
            "GIGW 3.0 Quality Guideline 25",
            "The department homepage contains visible public text, service descriptions, notices, and citizen guidance for language quality analysis.",
            "text corpus for spelling and grammar analysis",
        ),
        (
            "A09",
            "GIGW 3.0 Accessibility Guideline 9",
            "The page instruction says use the red button and see the icon as shown to continue.",
            "sensory-only instruction risk indicators",
        ),
        (
            "A32",
            "GIGW 3.0 Accessibility Guideline 32",
            "The form label and section heading describe the service purpose and search feedback topic.",
            "heading and label topic-purpose signals",
        ),
        (
            "A39",
            "GIGW 3.0 Accessibility Guideline 39",
            "The page contains Hindi and English language passages, translation text, captions, and regional content.",
            "passage language-change indicators",
        ),
        (
            "A43",
            "GIGW 3.0 Accessibility Guideline 43",
            "Repeated navigation links, menu buttons, and component labels use the same text for common function and destination.",
            "consistent component-identification signals",
        ),
        (
            "A44",
            "GIGW 3.0 Accessibility Guideline 44",
            "The form shows required field and invalid email error text when mandatory input is missing.",
            "input-error text identification signals",
        ),
        (
            "A46",
            "GIGW 3.0 Accessibility Guideline 46",
            "The form error message suggests the correct valid format and gives an example for the input field.",
            "input-error correction suggestion signals",
        ),
        (
            "L01",
            "GIGW 3.0 Lifecycle Guideline 1",
            "The homepage navigation menu links to sitemap sections, service categories, schemes, and department information.",
            "information architecture and navigation evidence",
        ),
        (
            "L09",
            "GIGW 3.0 Lifecycle Guideline 9",
            "The public website contains paragraph text, service descriptions, notices, scheme details, and citizen instructions for spelling analysis.",
            "text corpus for spelling mistake analysis",
        ),
        (
            "L10",
            "GIGW 3.0 Lifecycle Guideline 10",
            "The Hindi and English page versions contain Unicode text, bilingual content, language links, and translated page text.",
            "bilingual Unicode and language-pair signals",
        ),
    ],
)
def test_local_nlp_adapter_matches_all_added_nlp_profiles(
    clause_id: str,
    reference: str,
    value: str,
    expected_label: str,
) -> None:
    task = _task(
        clause_id=clause_id,
        reference=reference,
        evidence_items=[
            {
                "evidence_id": "ev:text",
                "evidence_type": "rendered_text",
                "source_layer": "rendered_page",
                "page_url": "https://example.gov.in/page",
                "key": "visible_text_sample",
                "summary": "Clause-relevant visible text.",
                "value": value,
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:text"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "partial"
    assert expected_label in candidate["reasoning_summary"]
    assert candidate["evidence_ids"] == ["ev:text"]
    assert validation.valid is True


def test_local_nlp_adapter_matches_generic_link_purpose_profile() -> None:
    task = _task(
        clause_id="A30",
        reference="GIGW 3.0 Accessibility Guideline 30",
        evidence_items=[
            {
                "evidence_id": "ev:generic_link",
                "evidence_type": "link_text",
                "source_layer": "html",
                "page_url": "https://example.gov.in/services",
                "key": "generic_link_text",
                "summary": "Generic link text found in service cards.",
                "value": "Several service cards use generic links such as click here, read more, and view details.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:generic_link"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert "generic link-purpose issue indicators" in candidate["reasoning_summary"]
    assert "click here" in candidate["reasoning_summary"]


def test_local_nlp_adapter_emits_fail_only_when_issue_terms_and_task_allow_final_fail() -> None:
    task = _task(
        clause_id="A30",
        reference="GIGW 3.0 Accessibility Guideline 30",
        final_judgement_allowed=True,
        allowed_final_statuses=["fail"],
        allowed_output_statuses=["abstain", "partial", "fail"],
        evidence_items=[
            {
                "evidence_id": "ev:generic_link",
                "evidence_type": "link_text",
                "source_layer": "html",
                "page_url": "https://example.gov.in/services",
                "key": "generic_link_text",
                "summary": "Generic link text found in service cards.",
                "value": "Service cards use generic links such as click here, read more and download here.",
                "evidence_quality": "verified",
            }
        ],
        evidence_ids=["ev:generic_link"],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)
    validation = validate_ai_candidate(candidate, task)

    assert candidate["status"] == "fail"
    assert candidate["evidence_ids"] == ["ev:generic_link"]
    assert "direct textual failure signal" in candidate["reasoning_summary"]
    assert validation.valid is True


def test_local_nlp_adapter_abstains_for_text_only_profile_without_text() -> None:
    task = _task(
        clause_id="L09",
        reference="GIGW 3.0 Lifecycle Guideline 9",
        evidence_items=[],
        evidence_ids=[],
    )

    candidate = LocalNLPBoundedAdapter().generate(task)

    assert candidate["status"] == "abstain"
    assert "No sufficient textual evidence" in candidate["reasoning_summary"]


def test_local_nlp_profiles_validate_against_catalog_and_matrix() -> None:
    result = validate_local_nlp_profiles()

    assert result.valid is True
    assert result.summary["profile_clause_ids"] == [
        "A09",
        "A30",
        "A32",
        "A39",
        "A43",
        "A44",
        "A46",
        "L01",
        "L08",
        "L09",
        "L10",
        "Q03",
        "Q06",
        "Q07",
        "Q08",
        "Q09",
        "Q10",
        "Q14",
        "Q18",
        "Q24",
        "Q25",
    ]
    assert result.summary["nlp_matrix_clause_count"] == 21
    assert result.summary["missing_nlp_profile_clause_ids"] == []


def test_local_nlp_profile_validation_rejects_unknown_clause() -> None:
    result = validate_local_nlp_profiles(
        profiles={
            "ZZ99": ClauseNLPProfile(
                clause_id="ZZ99",
                label="invalid",
                required_term_groups=(("invalid",),),
            )
        }
    )

    assert result.valid is False
    assert "ZZ99: profile clause is not in the official catalog." in result.errors
