from __future__ import annotations

import json

from app.core.enums import AuditMode
from app.core.scoring import score_findings
from app.crawler.fetch_page import fetch_page
from app.scanners.accessibility.a01_alt_text import check as check_a01_alt_text
from app.scanners.base import Finding
from app.scanners.cybersecurity.s01_https import check as check_s01_https
from app.scanners.quality.q05_last_updated import check as check_q05_last_updated
from app.scanners.quality.q21_domain import check as check_q21_domain


CHECK_SIGNAL_MAP = {
    "Q05": ["has_last_updated", "last_updated_dates"],
    "Q09": ["has_about_link"],
    "Q10": ["has_contact_link", "email_count", "phone_number_count"],
    "Q11": ["has_feedback_link"],
    "Q12": ["has_india_gov_reference"],
    "Q14": ["has_help_link"],
    "Q17": ["title", "language", "meta_description", "meta_keywords"],
    "Q18.search": ["has_search"],
    "Q18.sitemap": ["has_sitemap_link"],
    "Q21": ["url_policy"],
    "Q24": ["social_link_count"],
    "A01": ["image_count", "images_missing_alt", "images_empty_alt"],
    "A27": ["has_skip_navigation", "skip_navigation_target_valid"],
    "A28": ["title"],
    "A31": ["has_search", "has_sitemap_link"],
    "A38": ["language"],
    "S02": ["is_https", "headers"],
    "L08": ["under_construction_indicators"],
    "L10": ["hindi_content_present"],
}

BACKEND_EVIDENCE_CLAUSES = {"Q04", "Q11", "Q22", "A47", "S01", "S03", "L02", "L03", "L05"}
VISUAL_REVIEW_CLAUSES = {"Q01", "Q02", "Q23"}
TEXT_REVIEW_CLAUSES = {"Q24", "Q25", "L01", "L09"}


def _completed_crawl_pages(page: dict) -> list[dict]:
    crawl = page.get("site_crawl") or {}
    return [
        crawl_page
        for crawl_page in crawl.get("pages", [])
        if crawl_page.get("status") == "completed"
    ]


def _primary_page_location(page: dict, evidence_type: str, signal: str, value: object | None = None) -> dict:
    return {
        "page_url": page.get("final_url"),
        "evidence_type": evidence_type,
        "signal": signal,
        "value": value,
        "source": "primary_page",
    }


def _matching_signal_locations(page: dict, signals: list[str]) -> list[dict]:
    completed_pages = _completed_crawl_pages(page)
    locations: list[dict] = []
    if not completed_pages:
        for signal in signals:
            locations.append(_primary_page_location(page, "page_signal", signal, page.get(signal)))
        return locations

    for crawl_page in completed_pages:
        page_signals = crawl_page.get("signals") or {}
        for signal in signals:
            if signal == "url_policy":
                continue
            if signal == "headers":
                value = crawl_page.get("headers") or {}
            elif signal == "is_https":
                value = str(crawl_page.get("final_url") or "").startswith("https")
            else:
                value = page_signals.get(signal)
            if value:
                locations.append(
                    {
                        "page_url": crawl_page.get("final_url"),
                        "evidence_type": "page_signal",
                        "signal": signal,
                        "value": value,
                        "source": crawl_page.get("source"),
                    }
                )

    if locations:
        return locations

    for signal in signals:
        locations.append(_primary_page_location(page, "missing_page_signal", signal, page.get(signal)))
    return locations


def _finding_signal_keys(finding: Finding) -> list[str]:
    if finding.sub_check_id and finding.sub_check_id in CHECK_SIGNAL_MAP:
        return CHECK_SIGNAL_MAP[finding.sub_check_id]
    if finding.check_key and f"{finding.clause_id}.{finding.check_key}" in CHECK_SIGNAL_MAP:
        return CHECK_SIGNAL_MAP[f"{finding.clause_id}.{finding.check_key}"]
    return CHECK_SIGNAL_MAP.get(finding.clause_id, [])


def _evidence_locations_for_finding(page: dict, finding: Finding) -> list[dict]:
    signal_keys = _finding_signal_keys(finding)
    if signal_keys:
        locations = _matching_signal_locations(page, signal_keys)
        if finding.clause_id == "Q21":
            locations.append(
                {
                    "page_url": page.get("final_url"),
                    "evidence_type": "url_policy",
                    "signal": "domain_policy_status",
                    "value": page.get("domain_policy_status"),
                    "source": "url_policy",
                    "metadata": page.get("url_policy", {}),
                }
            )
        return locations

    if finding.clause_id in BACKEND_EVIDENCE_CLAUSES:
        return [
            {
                "page_url": page.get("final_url"),
                "evidence_type": "backend_evidence_required",
                "signal": "document_or_backend_proof",
                "value": finding.status,
                "source": "audit_matrix",
            }
        ]

    if finding.clause_id in VISUAL_REVIEW_CLAUSES:
        return [
            {
                "page_url": page.get("final_url"),
                "evidence_type": "visual_review_target",
                "signal": "rendered_homepage_or_entry_page",
                "value": finding.status,
                "source": "crawler_primary_page",
            }
        ]

    if finding.clause_id in TEXT_REVIEW_CLAUSES:
        return [
            {
                "page_url": page.get("final_url"),
                "evidence_type": "text_review_target",
                "signal": "visible_text_or_link_context",
                "value": finding.status,
                "source": "crawler_text_extraction",
            }
        ]

    return [
        {
            "page_url": page.get("final_url"),
            "evidence_type": "audit_scope",
            "signal": "primary_audit_page",
            "value": finding.status,
            "source": "scanner_fallback",
        }
    ]


def _attach_evidence_locations(page: dict, findings: list[Finding]) -> None:
    for finding in findings:
        finding.evidence_locations = _evidence_locations_for_finding(page, finding)


def run_quality_checks(page: dict) -> list[Finding]:
    findings = []

    findings.append(Finding(
        clause_id="Q01",
        domain="quality",
        title="Government emblem/logo prominently displayed",
        status="manual",
        severity="critical",
        evidence=(
            "AI-assisted visual verification is required. The current scanner has not yet run "
            "VLM/screenshot emblem detection, so this cannot be treated as a pass or fail."
        ),
        fix="Display the State Emblem of India prominently on the homepage with correct alt text.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 1",
        manual_review_reason="Pending rendered screenshot plus VLM emblem/logo prominence verification.",
        metadata={"target_method": "vlm", "current_evidence_depth": "not_implemented"},
    ))

    findings.append(Finding(
        clause_id="Q02",
        domain="quality",
        title="Ownership information displayed on homepage",
        status="manual",
        severity="major",
        evidence=(
            "AI-assisted ownership verification is required. The current scanner has not yet "
            "validated header/footer organisation identity using rendered text or screenshots."
        ),
        fix="Display the government organisation name in the header or footer on every page.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 2",
        manual_review_reason="Pending rendered DOM/VLM validation of organisation ownership text.",
        metadata={"target_method": "vlm_and_nlp", "current_evidence_depth": "not_implemented"},
    ))

    findings.append(check_q05_last_updated(page))

    has_about = bool(page.get("has_about_link"))
    findings.append(Finding(
        clause_id="Q09",
        domain="quality",
        title="'About Us' section present and linked",
        status="partial",
        severity="major",
        evidence=(
            "About link found. Content usefulness and update/review mechanism still require NLP/backend validation."
            if has_about
            else "No About Us link was detected in the collected public-page evidence."
        ),
        fix="Add an About Us page describing the government organisation and link it from the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 9",
        manual_review_reason=(
            "Current implementation detects only link presence; semantic content quality is not yet verified."
            if has_about
            else "Absence in the bounded crawl does not prove that useful organisation information is unavailable."
        ),
        metadata={"current_evidence_depth": "link_presence_only"},
    ))

    has_contact = bool(page.get("has_contact_link"))
    email_count = int(page.get("email_count") or 0)
    phone_count = int(page.get("phone_number_count") or 0)
    has_contact_details = email_count > 0 or phone_count > 0
    findings.append(Finding(
        clause_id="Q10",
        domain="quality",
        title="'Contact Us' page present and linked from homepage",
        status="partial",
        severity="critical",
        evidence=(
            (
                "Contact evidence found. "
                f"Contact link: {'yes' if has_contact else 'no'}; "
                f"emails detected: {email_count}; phone numbers detected: {phone_count}. "
                "Complete address, role coverage and public-dealing timings are not yet semantically verified."
            )
            if has_contact
            or has_contact_details
            else "No Contact Us link, email address, or phone number was detected in the collected public-page evidence."
        ),
        fix="Add a Contact Us page with address, phone, email and link it from the homepage and all pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 10",
        manual_review_reason=(
            "Current implementation detects contact links/email/phone evidence; address completeness, role coverage and timings are pending NLP/backend validation."
            if has_contact or has_contact_details
            else "Absence in the bounded crawl does not prove that a complete Contact Us page is unavailable."
        ),
        metadata={
            "current_evidence_depth": "link_and_contact_detail_presence",
            "email_count": email_count,
            "phone_number_count": phone_count,
        },
    ))

    has_feedback = bool(page.get("has_feedback_link"))
    findings.append(Finding(
        clause_id="Q11",
        domain="quality",
        title="Feedback collection mechanism present",
        status="partial",
        severity="major",
        evidence=(
            "Feedback link found. Form functionality and response workflow are not yet verified."
            if has_feedback
            else "No feedback link was detected in the collected public-page evidence."
        ),
        fix="Add an online feedback form and link it prominently from the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 11",
        manual_review_reason=(
            "Current implementation detects only link presence; backend workflow proof is pending."
            if has_feedback
            else "Absence in the bounded crawl does not prove that no online feedback and response mechanism exists."
        ),
        metadata={"current_evidence_depth": "link_presence_only"},
    ))

    has_national_portal_reference = bool(page.get("has_india_gov_reference"))
    findings.append(Finding(
        clause_id="Q12",
        domain="quality",
        title="Prominent link to National Portal (india.gov.in) present",
        status="partial",
        severity="major",
        evidence=(
            "Reference to india.gov.in found. Prominence and all-page availability are not yet verified."
            if has_national_portal_reference
            else "No reference to india.gov.in was detected in the collected public-page evidence."
        ),
        fix="Add a prominent link to india.gov.in on the homepage and all important pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 12",
        manual_review_reason=(
            "Current implementation detects reference presence only; prominence and template coverage are pending."
            if has_national_portal_reference
            else "Absence in the bounded crawl does not prove the link is missing from the required complete scope."
        ),
        metadata={"current_evidence_depth": "reference_presence_only"},
    ))

    has_help = bool(page.get("has_help_link"))
    findings.append(Finding(
        clause_id="Q14",
        domain="quality",
        title="Help section linked from all pages",
        status="partial",
        severity="minor",
        evidence=(
            "Help link found. Help content coverage and all-page availability are not yet verified."
            if has_help
            else "No Help link was detected in the collected public-page evidence."
        ),
        fix="Add a Help section explaining navigation, file formats, and plug-ins. Link from all pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 14",
        manual_review_reason=(
            "Current implementation detects only link presence; help content adequacy is pending."
            if has_help
            else "Absence in the bounded crawl does not prove that a Help section is unavailable."
        ),
        metadata={"current_evidence_depth": "link_presence_only"},
    ))

    has_title = bool(page.get("title"))
    has_lang = bool(page.get("language"))
    has_description = bool(page.get("meta_description"))
    has_keywords = bool(page.get("meta_keywords"))

    if has_title and has_lang and has_description and has_keywords:
        status_q17 = "partial"
        evidence_q17 = (
            f"Title: '{page.get('title')}' | Lang: '{page.get('language')}' | Description and keywords present. "
            "Appropriateness and complete-site consistency remain unverified."
        )
    elif has_title and has_lang:
        status_q17 = "partial"
        evidence_q17 = "Title and lang attribute found but meta description or keywords missing."
    else:
        status_q17 = "fail"
        evidence_q17 = "Page title, language attribute or metadata missing."

    findings.append(Finding(
        clause_id="Q17",
        domain="quality",
        title="Page title, language attribute and metadata present",
        status=status_q17,
        severity="major",
        evidence=evidence_q17,
        fix="Ensure every page has a descriptive <title>, lang attribute on <html>, meta description and keywords.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 17",
        manual_review_reason=(
            "Presence is verified, but appropriateness and complete-site consistency remain unverified."
            if status_q17 == "partial"
            else None
        ),
        metadata={"current_evidence_depth": "metadata_presence"},
    ))

    status_search = "partial"
    findings.append(Finding(
        clause_id="Q18",
        sub_check_id="Q18.search",
        check_key="search_present",
        domain="quality",
        title="Search functionality present on homepage",
        status=status_search,
        severity="major",
        evidence=(
            "Search input or search link found as supporting minimum-content evidence."
            if page.get("has_search")
            else "No search box or search link was detected in the collected evidence."
        ),
        fix="Add a Search box in a consistent location, preferably the top of page, on all pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 18",
        manual_review_reason=(
            "Search presence alone does not establish that all prescribed minimum content is present."
        ),
        metadata={"current_evidence_depth": "minimum_content_search_signal"},
    ))

    status_sitemap = "partial"
    findings.append(Finding(
        clause_id="Q18",
        sub_check_id="Q18.sitemap",
        check_key="sitemap_present",
        domain="quality",
        title="Sitemap link present on homepage",
        status=status_sitemap,
        severity="major",
        evidence=(
            "Sitemap link found as supporting minimum-content evidence."
            if page.get("has_sitemap_link")
            else "No sitemap link was detected in the collected evidence."
        ),
        fix="Add a Sitemap link on the homepage and all pages for navigation and accessibility.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 18",
        manual_review_reason=(
            "Sitemap presence alone does not establish that all prescribed minimum content is present."
        ),
        metadata={"current_evidence_depth": "minimum_content_sitemap_signal"},
    ))

    findings.append(check_q21_domain(page))

    social_link_count = int(page.get("social_link_count") or 0)
    findings.append(Finding(
        clause_id="Q24",
        domain="quality",
        title="Social media integration present",
        status="partial",
        severity="minor",
        evidence=(
            f"Social media link evidence found: {social_link_count} link(s). "
            "Official profile ownership, prominence and rendered icon placement are not yet verified."
            if social_link_count
            else "No social media profile links were detected in the collected public-page evidence."
        ),
        fix="Integrate prominent links to official social media profiles such as X, Facebook and YouTube.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 24",
        manual_review_reason=(
            "Pending official-profile verification, prominence and rendered icon validation."
            if social_link_count
            else "Absence in the bounded crawl does not prove that social-media integration is unavailable."
        ),
        metadata={
            "target_method": "nlp_and_browser_automation",
            "current_evidence_depth": "social_link_presence",
            "social_link_count": social_link_count,
        },
    ))

    findings.append(Finding(
        clause_id="Q25",
        domain="quality",
        title="Content free from spelling and grammatical errors",
        status="manual",
        severity="major",
        evidence=(
            "AI/NLP language-quality verification is pending. The current scanner has not yet "
            "run spell, grammar, glossary or false-positive filtering."
        ),
        fix="Use automated spell-check tools and manual review before publishing content.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 25",
        manual_review_reason="Pending NLP grammar/spell checks with government-term glossary exceptions.",
        metadata={"target_method": "nlp", "current_evidence_depth": "not_implemented"},
    ))

    return findings


def run_accessibility_checks(page: dict) -> list[Finding]:
    findings = []

    findings.append(check_a01_alt_text(page))

    title = str(page.get("title") or "").strip()
    if not title:
        status_a28 = "fail"
        evidence_a28 = "No page title found. Screen readers rely on page title for navigation."
        title_review_reason = None
    elif title.casefold() in {"document", "home", "homepage", "new page", "page", "untitled", "website"}:
        status_a28 = "fail"
        evidence_a28 = f"Known filler or placeholder page title found: '{title}'."
        title_review_reason = None
    else:
        status_a28 = "partial"
        evidence_a28 = f"Page title is present: '{title}'. Its descriptive adequacy has not been judged."
        title_review_reason = "Title presence is verified, but descriptive quality requires semantic review."

    findings.append(Finding(
        clause_id="A28",
        domain="accessibility",
        title="Web page has descriptive title (WCAG 2.4.2)",
        status=status_a28,
        severity="major",
        evidence=evidence_a28,
        fix="Ensure every page has a unique, descriptive <title> that includes the organisation name.",
        automatable=True,
        reference="WCAG 2.1 - 2.4.2",
        manual_review_reason=title_review_reason,
        metadata={"current_evidence_depth": "single_page_title_presence"},
    ))

    has_skip_navigation = bool(page.get("has_skip_navigation"))
    skip_target_valid = bool(page.get("skip_navigation_target_valid"))
    if has_skip_navigation and skip_target_valid:
        status_a27 = "partial"
        evidence_a27 = (
            "A skip-navigation link was found and its in-page destination target exists. "
            "Applicability and complete-site consistency remain unverified."
        )
    elif has_skip_navigation:
        status_a27 = "partial"
        evidence_a27 = (
            "A skip-navigation link was found, but it does not point to a valid in-page destination target."
        )
    else:
        status_a27 = "partial"
        evidence_a27 = (
            "No skip-navigation link was found near the start of the page. Another bypass mechanism "
            "may still satisfy the clause."
        )
    findings.append(Finding(
        clause_id="A27",
        domain="accessibility",
        title="Skip navigation link available (WCAG 2.4.1)",
        status=status_a27,
        severity="major",
        evidence=evidence_a27,
        fix=(
            "Add a 'Skip to main content' link near the start of every page and ensure its fragment "
            "points to the real main-content container."
        ),
        automatable=True,
        reference="WCAG 2.1 - 2.4.1",
        manual_review_reason=(
            "Skip-link evidence alone cannot prove whether every applicable page provides a valid "
            "mechanism to bypass repeated content."
        ),
        metadata={"current_evidence_depth": "single_page_skip_link_screening"},
    ))

    lang = page.get("language")
    status_a38 = "partial" if lang else "fail"
    findings.append(Finding(
        clause_id="A38",
        domain="accessibility",
        title="Default language of page programmatically determined (WCAG 3.1.1)",
        status=status_a38,
        severity="critical",
        evidence=(
            f"lang='{lang}' found on <html> element."
            if status_a38 == "pass"
            else "No lang attribute found on <html> element. Screen readers cannot determine language."
        ),
        fix="Add lang='en' or the appropriate language code to the <html> element on every page.",
        automatable=True,
        reference="WCAG 2.1 - 3.1.1",
        manual_review_reason=(
            "The default language is declared on the current page, but every page has not been verified."
            if status_a38 == "partial"
            else None
        ),
        metadata={"current_evidence_depth": "single_page_language_declaration"},
    ))

    has_search = page.get("has_search", False)
    has_sitemap = page.get("has_sitemap_link", False)
    has_navigation = bool(page.get("has_nav"))
    observed_methods = [
        method
        for method, present in (
            ("site navigation", has_navigation),
            ("search", has_search),
            ("sitemap", has_sitemap),
        )
        if present
    ]
    status_a31 = "partial"
    evidence_a31 = (
        f"Observed page-location methods: {', '.join(observed_methods) if observed_methods else 'none detected'}. "
        "Other navigation mechanisms, functionality, page-set scope and process-step exceptions remain unverified."
    )

    findings.append(Finding(
        clause_id="A31",
        domain="accessibility",
        title="Multiple ways to locate a page (WCAG 2.4.5)",
        status=status_a31,
        severity="major",
        evidence=evidence_a31,
        fix="Provide at least two functional ways to locate pages within the site, except for applicable process-result or process-step pages.",
        automatable=True,
        reference="WCAG 2.1 - 2.4.5",
        manual_review_reason=(
            "Observed navigation mechanisms do not prove functionality, complete page-set coverage, "
            "or whether an exception applies."
        ),
        metadata={
            "current_evidence_depth": "navigation_method_presence",
            "observed_methods": observed_methods,
        },
    ))

    return findings


def run_cybersecurity_checks(page: dict) -> list[Finding]:
    findings = []

    findings.append(check_s01_https(page))

    findings.append(Finding(
        clause_id="S01",
        domain="cybersecurity",
        title="Security audit certificate issued by NIC/STQC/CERT-In",
        status="manual",
        severity="critical",
        evidence=(
            "Backend evidence is required. A public crawl cannot prove that a valid security "
            "audit certificate has been issued and accepted."
        ),
        fix="Obtain a valid security audit clearance certificate from NIC, STQC, or a CERT-In empanelled lab.",
        automatable=True,
        reference="GIGW 3.0 Cybersecurity Guideline 1",
        manual_review_reason="Pending backend document upload, OCR and authenticity review.",
        metadata={"target_method": "backend_audit_document_ai", "current_evidence_depth": "backend_required"},
    ))

    findings.append(Finding(
        clause_id="S03",
        domain="cybersecurity",
        title="Security, Privacy, and Contingency Management policies approved",
        status="manual",
        severity="critical",
        evidence=(
            "Backend policy evidence is required. Public pages can expose privacy policy text, "
            "but they cannot prove approval of all required policies."
        ),
        fix="Define, approve, publish where citizen-facing, and maintain Security Policy, Privacy Policy, and Contingency Management Plan records.",
        automatable=True,
        reference="GIGW 3.0 Cybersecurity Guideline 3",
        manual_review_reason="Pending backend policy-document upload, OCR and approval-metadata review.",
        metadata={"target_method": "backend_audit_document_ai", "current_evidence_depth": "backend_required"},
    ))

    return findings


def run_lifecycle_checks(page: dict) -> list[Finding]:
    findings = []

    all_links = page.get("all_links", [])

    findings.append(Finding(
        clause_id="L07",
        domain="lifecycle",
        title="Website or app does not have broken links",
        status="manual",
        severity="major",
        evidence="Full broken-link verification requires multi-page crawl and HTTP status checks for discovered links.",
        fix="Run a complete internal and external link crawl, fix broken destinations, and keep recurring link-monitoring records.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline 7",
        manual_review_reason="Current prototype only has crawl inventory; full link status verification is pending.",
        metadata={"planned_automation": "multi_page_link_checker"},
    ))

    under_construction = [
        link
        for link in all_links
        if link and (
            "under-construction" in link.lower()
            or "coming-soon" in link.lower()
        )
    ]
    under_construction_indicators = page.get("under_construction_indicators") or []

    status_l08 = "fail" if under_construction or under_construction_indicators else "partial"
    findings.append(Finding(
        clause_id="L08",
        domain="lifecycle",
        title="Website or app does not have under-construction pages",
        status=status_l08,
        severity="major",
        evidence=(
            f"Under-construction evidence found. Links: {under_construction}; page indicators: {under_construction_indicators}"
            if status_l08 == "fail"
            else "No under-construction or coming-soon indicators were detected in the current bounded evidence."
        ),
        fix="Remove public links to under-construction, coming-soon, placeholder, or incomplete pages.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline 8",
        manual_review_reason=(
            None
            if status_l08 == "fail"
            else "The bounded scanner result cannot prove that the complete website contains no under-construction pages."
        ),
        metadata={"current_evidence_depth": "bounded_indicator_screening"},
    ))

    hindi_present = bool(page.get("hindi_content_present", False))
    findings.append(Finding(
        clause_id="L10",
        domain="lifecycle",
        title="Hindi and English versions use Unicode",
        status="partial",
        severity="major",
        evidence=(
            "Devanagari characters detected. Unicode/parity validation for Hindi-English page pairs is still pending."
            if hindi_present
            else "No Hindi/Devanagari content was detected in the collected public-page evidence. Full parity and Unicode checks remain pending."
        ),
        fix="Provide Hindi and English versions, use Unicode characters, avoid junk characters, and maintain equivalent content across both versions.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline 10",
        manual_review_reason=(
            "Current implementation detects script presence only; bilingual pairing and semantic parity are pending."
            if hindi_present
            else "Absence in the bounded crawl does not prove that Hindi and English versions are unavailable."
        ),
        metadata={"current_evidence_depth": "script_presence_only"},
    ))

    return findings


def run_full_audit(page: dict) -> dict:
    if page.get("status") == "failed":
        return {
            "status": "failed",
            "error": page.get("error"),
            "findings": [],
            "score": {},
        }

    findings = (
        run_quality_checks(page)
        + run_accessibility_checks(page)
        + run_cybersecurity_checks(page)
        + run_lifecycle_checks(page)
    )
    _attach_evidence_locations(page, findings)
    for finding in findings:
        finding.audit_mode = page.get("audit_mode", AuditMode.READINESS.value)

    return {
        "status": "completed",
        "url": page.get("final_url"),
        "score": score_findings(findings),
        "findings": [finding.to_dict() for finding in findings],
    }


if __name__ == "__main__":
    page_data = fetch_page("https://www.india.gov.in/")
    result = run_full_audit(page_data)
    print(json.dumps(result, indent=2))
