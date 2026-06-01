from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal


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

    def to_dict(self) -> dict:
        return {
            "clause_id": self.clause_id,
            "domain": self.domain,
            "title": self.title,
            "status": self.status,
            "severity": self.severity,
            "evidence": self.evidence,
            "fix": self.fix,
            "automatable": self.automatable,
            "reference": self.reference,
        }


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
    status_q05 = "pass" if page.get("has_last_updated") else "fail"
    findings.append(Finding(
        clause_id="Q05",
        domain="quality",
        title="Last updated/reviewed date displayed on homepage",
        status=status_q05,
        severity="major",
        evidence=(
            "Last updated date found on page."
            if status_q05 == "pass"
            else "No 'last updated', 'last reviewed' or 'updated on' text found on page."
        ),
        fix="Display the last updated or reviewed date prominently on the homepage.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 5",
    ))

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
        clause_id="Q18a",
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
        clause_id="Q18b",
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
    status_q21 = "pass" if page.get("is_gov_in_domain") else "fail"
    findings.append(Finding(
        clause_id="Q21",
        domain="quality",
        title="Website uses gov.in or nic.in domain",
        status=status_q21,
        severity="critical",
        evidence=(
            f"Domain confirmed as government domain: {page.get('final_url')}"
            if status_q21 == "pass"
            else f"URL does not appear to be on gov.in or nic.in: {page.get('final_url')}"
        ),
        fix="Register and host the website exclusively on a gov.in or nic.in domain.",
        automatable=True,
        reference="GIGW 3.0 Quality Guideline 21",
    ))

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

    # A01 — Alt text for non-text content (WCAG 1.1.1)
    missing = page.get("images_missing_alt", 0)
    empty = page.get("images_empty_alt", 0)
    total = page.get("image_count", 0)

    if missing == 0 and total > 0:
        status_a01 = "pass"
        evidence_a01 = f"All {total} images have alt attributes. Note: quality of alt text requires VLM check."
    elif missing > 0:
        status_a01 = "fail"
        evidence_a01 = f"{missing} of {total} images are missing alt attribute entirely."
    else:
        status_a01 = "pass"
        evidence_a01 = f"Alt attributes present on all images. {empty} use empty alt (decorative)."

    findings.append(Finding(
        clause_id="A01",
        domain="accessibility",
        title="All non-text content has text alternative (WCAG 1.1.1)",
        status=status_a01,
        severity="critical",
        evidence=evidence_a01,
        fix="Add descriptive alt text to all non-decorative images. Use empty alt='' for decorative images.",
        automatable=True,
        reference="WCAG 2.1 – 1.1.1",
    ))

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

    # S01 — HTTPS enforced
    status_s01 = "pass" if page.get("is_https") else "fail"
    findings.append(Finding(
        clause_id="S01",
        domain="cybersecurity",
        title="Website served over HTTPS",
        status=status_s01,
        severity="critical",
        evidence=(
            f"Final URL uses HTTPS: {page.get('final_url')}"
            if status_s01 == "pass"
            else f"Website NOT served over HTTPS: {page.get('final_url')}. All data is transmitted insecurely."
        ),
        fix="Obtain an SSL/TLS certificate and enforce HTTPS with HSTS. Redirect all HTTP to HTTPS.",
        automatable=True,
        reference="GIGW 3.0 Cybersecurity Guideline S2 — HTTPS & HSTS",
    ))

    # S02 — Security audit certificate (manual)
    findings.append(Finding(
        clause_id="S02",
        domain="cybersecurity",
        title="Security audit certificate issued by NIC/STQC/CERT-In",
        status="manual",
        severity="critical",
        evidence="Requires backend document verification — cannot be checked via URL crawl.",
        fix="Obtain a valid security audit clearance certificate from NIC, STQC, or a CERT-In empanelled lab.",
        automatable=False,
        reference="GIGW 3.0 Cybersecurity Guideline S1",
    ))

    return findings


def run_lifecycle_checks(page: dict) -> list[Finding]:
    findings = []

    # L07 — No broken links (partial check — checks for under construction)
    all_links = page.get("all_links", [])
    under_construction = [
        l for l in all_links
        if l and "under-construction" in l.lower() or
        (l and "coming-soon" in l.lower())
    ]

    status_l07 = "fail" if under_construction else "pass"
    findings.append(Finding(
        clause_id="L07",
        domain="lifecycle",
        title="No broken links or under-construction pages",
        status=status_l07,
        severity="major",
        evidence=(
            f"Under-construction links found: {under_construction}"
            if status_l07 == "fail"
            else "No under-construction links detected on homepage. Full broken link scan requires deep crawl."
        ),
        fix="Remove all links to under-construction pages. Use a broken link checker regularly.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline L7",
    ))

    # L10 — Bilingual content (Hindi + English)
    hindi_present = page.get("hindi_content_present", False)
    status_l10 = "pass" if hindi_present else "fail"
    findings.append(Finding(
        clause_id="L10",
        domain="lifecycle",
        title="Website is bilingual — Hindi and English content present",
        status=status_l10,
        severity="major",
        evidence=(
            "Devanagari (Hindi) characters detected on page."
            if status_l10 == "pass"
            else "No Hindi/Devanagari content detected. GIGW requires bilingual content with prominent language toggle."
        ),
        fix="Provide all key content in both Hindi and English. Add a prominent language selection link.",
        automatable=True,
        reference="GIGW 3.0 Lifecycle Guideline L10",
    ))

    return findings


def score_findings(findings: list[Finding]) -> dict:
    total = len(findings)
    passed = sum(1 for f in findings if f.status == "pass")
    failed = sum(1 for f in findings if f.status == "fail")
    partial = sum(1 for f in findings if f.status == "partial")
    manual = sum(1 for f in findings if f.status == "manual")

    critical_fails = sum(
        1 for f in findings
        if f.status == "fail" and f.severity == "critical"
    )

    automatable_total = sum(1 for f in findings if f.automatable)
    automatable_passed = sum(
        1 for f in findings if f.automatable and f.status == "pass"
    )

    score = round((passed / (total - manual)) * 100) if (total - manual) > 0 else 0

    return {
        "total_checks": total,
        "passed": passed,
        "failed": failed,
        "partial": partial,
        "manual_review_required": manual,
        "critical_failures": critical_fails,
        "automatable_checks": automatable_total,
        "automatable_passed": automatable_passed,
        "compliance_score": score,
        "rating": (
            "High Risk" if critical_fails > 0
            else "Needs Improvement" if score < 60
            else "Partially Compliant" if score < 80
            else "Largely Compliant"
        ),
    }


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