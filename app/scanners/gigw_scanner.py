from __future__ import annotations

from app.core.enums import AuditMode
from app.core.scoring import score_findings
from app.scanners.accessibility.a01_alt_text import check as check_a01_alt_text
from app.scanners.base import Finding
from app.scanners.cybersecurity.s01_https import check as check_s01_https
from app.scanners.quality.q05_last_updated import check as check_q05_last_updated
from app.scanners.quality.q21_domain import check as check_q21_domain


def run_quality_checks(page: dict) -> list[Finding]:
    findings = []

    # Q01 — Government emblem/logo displayed
    findings.append(Finding(
        clause_id="Q01",
        domain="quality",
        title="Government emblem/logo prominently displayed",
        status="manual",
        severity="critical",
        evidence="Visual check required — automated emblem detection via VLM planned for Week 6.",
        fix="Display the State Emblem of India prominently on the homepage with correct alt text.",
        automatable=False,
        reference="GIGW 3.0 Quality Guideline 1",
    ))

    # Q02 — Ownership information displayed
    findings.append(Finding(
        clause_id="Q02",
        domain="quality",
        title="Ownership information displayed on homepage",
        status="manual",
        severity="major",
        evidence="Requires visual inspection of header/footer for ministry/department name.",
        fix="Display the government organisation name in the header or footer on every page.",
        automatable=False,
        reference="GIGW 3.0 Quality Guideline 2",
    ))

    # Q05 — Last updated date on homepage
    findings.append(check_q05_last_updated(page))

    # Q09 — About Us page present
    status_q09 = "pass" if page.get("has_about_link") else "fail"
    findings.append(Finding(
        clause_id="Q09",
        domain="quality",
        title="'About Us' section present and linked",
        status=status_q09,
        severity="major",
        evidence=(
            "Link containing 'about' found in page navigation."
            if status_q09 == "pass"
            else "No 'About Us' link detected in page navigation."
        ),
        fix="Add an About Us page describing the government organisation and link it from the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 9",
    ))

    # Q10 — Contact Us page present
    status_q10 = "pass" if page.get("has_contact_link") else "fail"
    findings.append(Finding(
        clause_id="Q10",
        domain="quality",
        title="'Contact Us' page present and linked from homepage",
        status=status_q10,
        severity="critical",
        evidence=(
            "Contact link found in page navigation."
            if status_q10 == "pass"
            else "No Contact Us link detected. Citizens cannot reach the organisation."
        ),
        fix="Add a Contact Us page with address, phone, email and link it from the homepage and all pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 10",
    ))

    # Q11 — Feedback mechanism present
    status_q11 = "pass" if page.get("has_feedback_link") else "fail"
    findings.append(Finding(
        clause_id="Q11",
        domain="quality",
        title="Feedback collection mechanism present",
        status=status_q11,
        severity="major",
        evidence=(
            "Feedback link found on page."
            if status_q11 == "pass"
            else "No feedback link detected. Visitor feedback cannot be collected."
        ),
        fix="Add an online feedback form and link it prominently from the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 11",
    ))

    # Q12 — Link to National Portal (india.gov.in)
    status_q12 = "pass" if page.get("has_india_gov_reference") else "fail"
    findings.append(Finding(
        clause_id="Q12",
        domain="quality",
        title="Prominent link to National Portal (india.gov.in) present",
        status=status_q12,
        severity="major",
        evidence=(
            "Reference to india.gov.in found on page."
            if status_q12 == "pass"
            else "No reference to india.gov.in found. National Portal link is mandatory."
        ),
        fix="Add a prominent link to india.gov.in on the homepage and all important pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 12",
    ))

    # Q14 — Help section present
    status_q14 = "pass" if page.get("has_help_link") else "fail"
    findings.append(Finding(
        clause_id="Q14",
        domain="quality",
        title="Help section linked from all pages",
        status=status_q14,
        severity="minor",
        evidence=(
            "Help link found in navigation."
            if status_q14 == "pass"
            else "No Help link detected in page navigation."
        ),
        fix="Add a Help section explaining navigation, file formats, and plug-ins. Link from all pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 14",
    ))

    # Q17 — Page title and metadata present
    has_title = bool(page.get("title"))
    has_lang = bool(page.get("language"))
    has_description = bool(page.get("meta_description"))
    has_keywords = bool(page.get("meta_keywords"))

    if has_title and has_lang and has_description and has_keywords:
        status_q17 = "pass"
        evidence_q17 = f"Title: '{page.get('title')}' | Lang: '{page.get('language')}' | Description and keywords present."
    elif has_title and has_lang:
        status_q17 = "partial"
        evidence_q17 = f"Title and lang attribute found but meta description or keywords missing."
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
    ))

    # Q18 — Minimum content: search and sitemap
    status_search = "pass" if page.get("has_search") else "fail"
    findings.append(Finding(
        clause_id="Q18",
        sub_check_id="Q18.search",
        check_key="search_present",
        domain="quality",
        title="Search functionality present on homepage",
        status=status_search,
        severity="major",
        evidence=(
            "Search input or search link found."
            if status_search == "pass"
            else "No search box or search link detected on homepage."
        ),
        fix="Add a Search box in a consistent location (preferably top of page) on all pages.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 18",
    ))

    status_sitemap = "pass" if page.get("has_sitemap_link") else "fail"
    findings.append(Finding(
        clause_id="Q18",
        sub_check_id="Q18.sitemap",
        check_key="sitemap_present",
        domain="quality",
        title="Sitemap link present on homepage",
        status=status_sitemap,
        severity="minor",
        evidence=(
            "Sitemap link found."
            if status_sitemap == "pass"
            else "No sitemap link detected. Sitemap aids navigation and search engine indexing."
        ),
        fix="Add a Sitemap link on the homepage and all pages for navigation and accessibility.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 18",
    ))

    # Q21 — gov.in or nic.in domain
    findings.append(check_q21_domain(page))

    # Q24 — Social media integration
    findings.append(Finding(
        clause_id="Q24",
        domain="quality",
        title="Social media integration present",
        status="manual",
        severity="minor",
        evidence="Manual check required — social media icons/links require visual and functional verification.",
        fix="Integrate prominent links to official social media profiles (Twitter/X, Facebook, YouTube).",
        automatable=False,
        reference="GIGW 3.0 Quality Guideline 24",
    ))

    # Q25 — Language free from spelling errors
    findings.append(Finding(
        clause_id="Q25",
        domain="quality",
        title="Content free from spelling and grammatical errors",
        status="manual",
        severity="major",
        evidence="Automated grammar checking via LanguageTool planned for Week 5.",
        fix="Use automated spell-check tools and manual review before publishing content.",
        automatable=False,
        reference="GIGW 3.0 Quality Guideline 25",
    ))

    return findings


def run_accessibility_checks(page: dict) -> list[Finding]:
    findings = []

    findings.append(check_a01_alt_text(page))

    # A28 — Page title present and descriptive (WCAG 2.4.2)
    title = page.get("title")
    if title and len(title) > 10:
        status_a28 = "pass"
        evidence_a28 = f"Page title found: '{title}'"
    elif title:
        status_a28 = "partial"
        evidence_a28 = f"Page title present but may not be descriptive enough: '{title}'"
    else:
        status_a28 = "fail"
        evidence_a28 = "No page title found. Screen readers rely on page title for navigation."

    findings.append(Finding(
        clause_id="A28",
        domain="accessibility",
        title="Web page has descriptive title (WCAG 2.4.2)",
        status=status_a28,
        severity="major",
        evidence=evidence_a28,
        fix="Ensure every page has a unique, descriptive <title> that includes the organisation name.",
        automatable=True,
        reference="WCAG 2.1 – 2.4.2",
    ))

    # A27 — Skip navigation link (WCAG 2.4.1)
    status_a27 = "pass" if page.get("has_skip_navigation") else "fail"
    findings.append(Finding(
        clause_id="A27",
        domain="accessibility",
        title="Skip navigation link available (WCAG 2.4.1)",
        status=status_a27,
        severity="major",
        evidence=(
            "Skip navigation link found among first 5 links."
            if status_a27 == "pass"
            else "No skip navigation link found. Screen reader users must tab through all navigation on every page."
        ),
        fix="Add a 'Skip to main content' link as the very first link on every page.",
        automatable=True,
        reference="WCAG 2.1 – 2.4.1",
    ))

    # A38 — Language attribute on html element (WCAG 3.1.1)
    lang = page.get("language")
    status_a38 = "pass" if lang else "fail"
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
        fix="Add lang='en' (or appropriate language code) to the <html> element on every page.",
        automatable=True,
        reference="WCAG 2.1 – 3.1.1",
    ))

    # A31 — Multiple navigation methods: search + sitemap (WCAG 2.4.5)
    has_search = page.get("has_search", False)
    has_sitemap = page.get("has_sitemap_link", False)
    if has_search and has_sitemap:
        status_a31 = "pass"
        evidence_a31 = "Both search and sitemap navigation methods present."
    elif has_search or has_sitemap:
        status_a31 = "partial"
        evidence_a31 = f"Search: {'found' if has_search else 'missing'} | Sitemap: {'found' if has_sitemap else 'missing'}. Both required."
    else:
        status_a31 = "fail"
        evidence_a31 = "Neither search nor sitemap found. Users have only one way to navigate."

    findings.append(Finding(
        clause_id="A31",
        domain="accessibility",
        title="Multiple ways to locate a page: search and sitemap (WCAG 2.4.5)",
        status=status_a31,
        severity="major",
        evidence=evidence_a31,
        fix="Provide both a Search box and a Sitemap link on all pages.",
        automatable=True,
        reference="WCAG 2.1 – 2.4.5",
    ))

    return findings


def run_cybersecurity_checks(page: dict) -> list[Finding]:
    findings = []

    findings.append(check_s01_https(page))

    # S01 - Security audit certificate (backend verification)
    findings.append(Finding(
        clause_id="S01",
        domain="cybersecurity",
        title="Security audit certificate issued by NIC/STQC/CERT-In",
        status="manual",
        severity="critical",
        evidence="Requires backend document verification; cannot be checked via URL crawl.",
        fix="Obtain a valid security audit clearance certificate from NIC, STQC, or a CERT-In empanelled lab.",
        automatable=False,
        reference="GIGW 3.0 Cybersecurity Guideline 1",
    ))

    findings.append(Finding(
        clause_id="S03",
        domain="cybersecurity",
        title="Security, Privacy, and Contingency Management policies approved",
        status="manual",
        severity="critical",
        evidence="Requires backend verification of approved policies and consistency with citizen-facing website policies.",
        fix="Define, approve, publish where citizen-facing, and maintain Security Policy, Privacy Policy, and Contingency Management Plan records.",
        automatable=False,
        reference="GIGW 3.0 Cybersecurity Guideline 3",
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
        manual_review_reason="Current prototype only has homepage link extraction; deep crawl is pending.",
        metadata={"planned_automation": "multi_page_link_checker"},
    ))

    under_construction = [
        l for l in all_links
        if l and "under-construction" in l.lower() or
        (l and "coming-soon" in l.lower())
    ]

    status_l08 = "fail" if under_construction else "pass"
    findings.append(Finding(
        clause_id="L08",
        domain="lifecycle",
        title="Website or app does not have under-construction pages",
        status=status_l08,
        severity="major",
        evidence=(
            f"Under-construction links found: {under_construction}"
            if status_l08 == "fail"
            else "No under-construction or coming-soon links detected on the crawled page."
        ),
        fix="Remove public links to under-construction, coming-soon, placeholder, or incomplete pages.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline 8",
    ))

    hindi_present = page.get("hindi_content_present", False)
    status_l10 = "pass" if hindi_present else "fail"
    findings.append(Finding(
        clause_id="L10",
        domain="lifecycle",
        title="Hindi and English versions use Unicode",
        status=status_l10,
        severity="major",
        evidence=(
            "Devanagari (Hindi) characters detected on page."
            if status_l10 == "pass"
            else "No Hindi/Devanagari content detected on the crawled page. Full parity check requires crawling both language versions."
        ),
        fix="Provide Hindi and English versions, use Unicode characters, avoid junk characters, and maintain equivalent content across both versions.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline 10",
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
        run_quality_checks(page) +
        run_accessibility_checks(page) +
        run_cybersecurity_checks(page) +
        run_lifecycle_checks(page)
    )
    for finding in findings:
        finding.audit_mode = page.get("audit_mode", AuditMode.READINESS.value)

    return {
        "status": "completed",
        "url": page.get("final_url"),
        "score": score_findings(findings),
        "findings": [f.to_dict() for f in findings],
    }


if __name__ == "__main__":
    import json
    from app.crawler.fetch_page import fetch_page

    page_data = fetch_page("https://www.india.gov.in/")
    result = run_full_audit(page_data)
    print(json.dumps(result, indent=2))
