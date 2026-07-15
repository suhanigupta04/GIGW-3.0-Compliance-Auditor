from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding
from app.scanners.accessibility.sitewide import (
    check_a01_text_alternatives,
    check_a09_sensory_characteristics,
    check_a12_colour_not_only_visual_means,
    check_a13_autoplay_audio_control,
    check_a16_images_of_text,
    check_a27_skip_navigation,
    check_a28_page_titles,
    check_a30_link_purpose,
    check_a31_multiple_ways,
    check_a32_heading_label_purpose,
    check_a38_default_language,
    check_a42_repeated_navigation_order,
    check_a43_consistent_component_identification,
    check_a44_input_errors_identified,
    check_a45_form_labels,
    check_a46_error_suggestions,
    check_a48_markup_unique_ids,
    check_a49_name_role_value,
    check_l08_under_construction_pages,
)
from app.scanners.cybersecurity.s02_hosting_security import check as check_s02_hosting_security
from app.scanners.lifecycle.l07_broken_links import check as check_l07_broken_links
from app.scanners.lifecycle.sitewide import (
    check_l01_information_architecture,
    check_l04_availability_performance,
    check_l06_device_platform_testing,
    check_l09_spelling_quality,
    check_l10_unicode_bilingual,
)
from app.scanners.quality.sitewide import (
    check_q01_visual_identity,
    check_q02_ownership_information,
    check_q03_reproduced_document_sources,
    check_q05_homepage_last_updated,
    check_q06_downloadable_material_information,
    check_q07_required_attributes,
    check_q08_outdated_content_archival,
    check_q09_about_information,
    check_q10_contact_information,
    check_q11_feedback_mechanism,
    check_q12_national_portal_link,
    check_q14_help_link_coverage,
    check_q17_page_metadata,
    check_q18_minimum_content,
    check_q19_data_table_markup,
    check_q21_domain_policy,
    check_q23_related_site_visual_consistency,
    check_q24_social_media_integration,
    check_q25_language_quality,
)


EvidenceCheckFunction = Callable[[dict[str, Any]], Finding]


@dataclass(frozen=True)
class EvidenceCheckRegistration:
    clause_id: str
    check: EvidenceCheckFunction
    required_inputs: tuple[str, ...]
    description: str


EVIDENCE_CHECK_REGISTRY: tuple[EvidenceCheckRegistration, ...] = (
    EvidenceCheckRegistration(
        clause_id="Q01",
        check=check_q01_visual_identity,
        required_inputs=("crawl",),
        description="Inventory homepage emblem/logo candidates while preserving rendered VLM prominence boundary.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q02",
        check=check_q02_ownership_information,
        required_inputs=("crawl",),
        description="Map ownership/department identity text candidates across completed pages.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q03",
        check=check_q03_reproduced_document_sources,
        required_inputs=("crawl",),
        description="Inventory downloadable document contexts for source-citation signals without claiming ownership judgement.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q05",
        check=check_q05_homepage_last_updated,
        required_inputs=("crawl",),
        description="Verify a parsed displayed last-updated/reviewed date on confirmed acquired homepages.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q06",
        check=check_q06_downloadable_material_information,
        required_inputs=("crawl",),
        description="Check public title/format/size/usage metadata around downloadable material links.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q07",
        check=check_q07_required_attributes,
        required_inputs=("crawl",),
        description="Screen circular/document/scheme/service/notice pages for required public attribute signals.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q08",
        check=check_q08_outdated_content_archival,
        required_inputs=("crawl",),
        description="Screen time-sensitive public content for expiry/validity and archive signals.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q09",
        check=check_q09_about_information,
        required_inputs=("crawl",),
        description="Map discovered About pages and links without overclaiming content or update-mechanism quality.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q10",
        check=check_q10_contact_information,
        required_inputs=("crawl",),
        description="Map Contact pages, homepage links and public contact-detail signals.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q11",
        check=check_q11_feedback_mechanism,
        required_inputs=("crawl",),
        description="Map public feedback pages, links and online forms while preserving the backend-evidence boundary.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q12",
        check=check_q12_national_portal_link,
        required_inputs=("crawl",),
        description="Verify National Portal link destination and new-window target on acquired homepages.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q14",
        check=check_q14_help_link_coverage,
        required_inputs=("crawl",),
        description="Measure Help-link candidate coverage across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q17",
        check=check_q17_page_metadata,
        required_inputs=("crawl",),
        description="Verify required title, language and metadata presence across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q18",
        check=check_q18_minimum_content,
        required_inputs=("crawl",),
        description="Build separate homepage and subsequent-page minimum-content checklists.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q19",
        check=check_q19_data_table_markup,
        required_inputs=("crawl", "external_accessibility_analyses"),
        description="Combine static table inventory with table-specific axe-core evidence.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q21",
        check=check_q21_domain_policy,
        required_inputs=("url_policy",),
        description="Judge eligible-domain policy from the canonical URL policy result.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q23",
        check=check_q23_related_site_visual_consistency,
        required_inputs=("crawl", "vlm_screenshot_manifest", "related_properties"),
        description="Prepare related-site/app visual-consistency evidence without inventing cross-property judgement.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q24",
        check=check_q24_social_media_integration,
        required_inputs=("crawl",),
        description="Map social-media link integration candidates while preserving official-profile verification boundary.",
    ),
    EvidenceCheckRegistration(
        clause_id="Q25",
        check=check_q25_language_quality,
        required_inputs=("crawl",),
        description="Screen visible text for placeholder, junk/encoding and repeated-punctuation language-quality markers.",
    ),
    EvidenceCheckRegistration(
        clause_id="A01",
        check=check_a01_text_alternatives,
        required_inputs=("crawl",),
        description="Detect missing img alt attributes while preserving VLM boundary for text-alternative quality.",
    ),
    EvidenceCheckRegistration(
        clause_id="A09",
        check=check_a09_sensory_characteristics,
        required_inputs=("crawl",),
        description="Screen visible instruction text for sensory-characteristic-only operation cues.",
    ),
    EvidenceCheckRegistration(
        clause_id="A12",
        check=check_a12_colour_not_only_visual_means,
        required_inputs=("crawl", "vlm_screenshot_manifest"),
        description="Screen colour-only instruction candidates and prepare screenshot inputs for VLM visual-cue review.",
    ),
    EvidenceCheckRegistration(
        clause_id="A13",
        check=check_a13_autoplay_audio_control,
        required_inputs=("crawl",),
        description="Screen static media markup for autoplay audio lacking user controls.",
    ),
    EvidenceCheckRegistration(
        clause_id="A16",
        check=check_a16_images_of_text,
        required_inputs=("crawl", "vlm_screenshot_manifest"),
        description="Screen image-of-text candidates and prepare screenshot inputs for OCR/VLM review.",
    ),
    EvidenceCheckRegistration(
        clause_id="A27",
        check=check_a27_skip_navigation,
        required_inputs=("crawl",),
        description="Judge skip-navigation availability and target validity across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="A28",
        check=check_a28_page_titles,
        required_inputs=("crawl",),
        description="Detect missing, placeholder and repeated page titles across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="A30",
        check=check_a30_link_purpose,
        required_inputs=("crawl",),
        description="Screen generic link-purpose candidates across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="A31",
        check=check_a31_multiple_ways,
        required_inputs=("crawl",),
        description="Screen search, sitemap and navigation evidence for multiple ways to locate pages.",
    ),
    EvidenceCheckRegistration(
        clause_id="A32",
        check=check_a32_heading_label_purpose,
        required_inputs=("crawl",),
        description="Screen heading and label structure before semantic NLP judgement with retrieval grounding.",
    ),
    EvidenceCheckRegistration(
        clause_id="A38",
        check=check_a38_default_language,
        required_inputs=("crawl",),
        description="Judge default language declarations across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="A42",
        check=check_a42_repeated_navigation_order,
        required_inputs=("crawl",),
        description="Screen repeated top-link navigation order across comparable completed crawl pages.",
    ),
    EvidenceCheckRegistration(
        clause_id="A43",
        check=check_a43_consistent_component_identification,
        required_inputs=("crawl",),
        description="Screen same-destination link accessible-name consistency across completed crawl pages.",
    ),
    EvidenceCheckRegistration(
        clause_id="A44",
        check=check_a44_input_errors_identified,
        required_inputs=("crawl",),
        description="Screen static invalid-control/error-description evidence across completed crawl pages.",
    ),
    EvidenceCheckRegistration(
        clause_id="A45",
        check=check_a45_form_labels,
        required_inputs=("crawl",),
        description="Detect unlabeled user-input controls across every completed crawl page.",
    ),
    EvidenceCheckRegistration(
        clause_id="A46",
        check=check_a46_error_suggestions,
        required_inputs=("crawl",),
        description="Screen static invalid-control/correction-suggestion evidence across completed crawl pages.",
    ),
    EvidenceCheckRegistration(
        clause_id="A48",
        check=check_a48_markup_unique_ids,
        required_inputs=("crawl",),
        description="Detect duplicate HTML id values as directly testable markup uniqueness evidence.",
    ),
    EvidenceCheckRegistration(
        clause_id="A49",
        check=check_a49_name_role_value,
        required_inputs=("crawl", "external_accessibility_analyses"),
        description="Screen static programmatic-name gaps for form controls, iframes and SVG/interface graphics.",
    ),
    EvidenceCheckRegistration(
        clause_id="S02",
        check=check_s02_hosting_security,
        required_inputs=("security_evidence",),
        description="Judge public passive hosting-security evidence without claiming backend CIA verification.",
    ),
    EvidenceCheckRegistration(
        clause_id="L07",
        check=check_l07_broken_links,
        required_inputs=("crawl", "link_check"),
        description="Judge broken-link compliance from final bounded passive link evidence.",
    ),
    EvidenceCheckRegistration(
        clause_id="L01",
        check=check_l01_information_architecture,
        required_inputs=("crawl",),
        description="Summarize crawl graph, navigation, search, sitemap and classification evidence for IA review.",
    ),
    EvidenceCheckRegistration(
        clause_id="L04",
        check=check_l04_availability_performance,
        required_inputs=("crawl",),
        description="Summarize single-run HTTP availability and response-time evidence without claiming uptime.",
    ),
    EvidenceCheckRegistration(
        clause_id="L06",
        check=check_l06_device_platform_testing,
        required_inputs=("browser_evidence",),
        description="Summarize rendered browser/device evidence and responsive overflow observations.",
    ),
    EvidenceCheckRegistration(
        clause_id="L08",
        check=check_l08_under_construction_pages,
        required_inputs=("crawl",),
        description="Judge under-construction-page evidence across the completed crawl scope.",
    ),
    EvidenceCheckRegistration(
        clause_id="L09",
        check=check_l09_spelling_quality,
        required_inputs=("crawl",),
        description="Screen visible text for common spelling-error, junk-text and repeated-character candidates.",
    ),
    EvidenceCheckRegistration(
        clause_id="L10",
        check=check_l10_unicode_bilingual,
        required_inputs=("crawl", "multilingual_pair_manifest"),
        description="Screen Unicode, Hindi/English language-link and junk-text evidence for bilingual review.",
    ),
)


def validate_evidence_check_registry() -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    clause_ids = [registration.clause_id for registration in EVIDENCE_CHECK_REGISTRY]
    catalog_ids = {clause.clause_id for clause in get_clause_catalog().all()}
    matrix_by_id = {
        str(entry.get("clause_id")): entry
        for entry in load_automation_matrix().get("entries") or []
        if isinstance(entry, dict)
    }
    for clause_id in sorted({clause_id for clause_id in clause_ids if clause_ids.count(clause_id) > 1}):
        errors.append(f"Duplicate acquired-evidence check registration for {clause_id}.")
    for registration in EVIDENCE_CHECK_REGISTRY:
        if registration.clause_id not in catalog_ids:
            errors.append(f"Unknown acquired-evidence clause registration: {registration.clause_id}.")
        if not registration.required_inputs:
            errors.append(f"{registration.clause_id}: required_inputs must not be empty.")
        matrix_entry = matrix_by_id.get(registration.clause_id)
        if not matrix_entry:
            errors.append(f"{registration.clause_id}: automation matrix entry is missing.")
        elif matrix_entry.get("implementation_status") not in {"implemented", "partially_implemented"}:
            warnings.append(
                f"{registration.clause_id}: registered check is coded but matrix status is "
                f"{matrix_entry.get('implementation_status')!r}."
            )
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "registration_count": len(EVIDENCE_CHECK_REGISTRY),
        "registered_clause_ids": clause_ids,
    }


def run_acquired_evidence_checks(audit_result: dict[str, Any]) -> list[Finding]:
    return [registration.check(audit_result) for registration in EVIDENCE_CHECK_REGISTRY]


def merge_acquired_evidence_findings(
    existing_findings: list[dict[str, Any]],
    acquired_findings: list[Finding],
) -> list[dict[str, Any]]:
    replacement_ids = {finding.clause_id for finding in acquired_findings}
    retained = [
        finding
        for finding in existing_findings
        if str(finding.get("clause_id")) not in replacement_ids
    ]
    return retained + [finding.to_dict() for finding in acquired_findings]
