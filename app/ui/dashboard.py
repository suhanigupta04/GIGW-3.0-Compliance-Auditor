import streamlit as st
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.core.enums import AuditMode
from app.pipeline.orchestrator import run_audit_for_url

st.set_page_config(page_title="GIGW AuditAI", layout="wide")
st.title("GIGW 3.0 Compliance Auditor")
st.caption("AI-powered pre-audit tool for Indian government websites — NIC Internship Project")

audit_mode_label = st.selectbox(
    "Audit mode",
    [
        "Readiness check (any public website)",
        "Official GIGW pre-audit",
        "Staging/internal development check",
    ],
)
audit_mode = {
    "Readiness check (any public website)": AuditMode.READINESS,
    "Official GIGW pre-audit": AuditMode.OFFICIAL_PRE_AUDIT,
    "Staging/internal development check": AuditMode.STAGING,
}[audit_mode_label]

url = st.text_input("Enter website URL", placeholder="https://www.india.gov.in/")

if st.button("Run Audit", type="primary"):
    if not url.startswith("http"):
        st.error("Please enter a valid URL starting with https://")
    else:
        with st.spinner("Crawling website and running GIGW checks..."):
            result = run_audit_for_url(url, audit_mode=audit_mode)

        if result["status"] == "failed":
            st.error(f"Audit failed: {result['error']}")
        else:
            score = result["score"]
            findings = result["findings"]

            # Score header
            st.markdown("---")
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Compliance Score", f"{score['compliance_score']}%")
            col2.metric("Rating", score["rating"])
            col3.metric("Checks Passed", f"{score['passed']} / {score['total_checks']}")
            col4.metric("Critical Failures", score["critical_failures"])

            st.markdown("---")

            # Domain tabs
            tab1, tab2, tab3, tab4 = st.tabs([
                "Quality", "Accessibility", "Cybersecurity", "Lifecycle"
            ])

            domain_map = {
                "quality": tab1,
                "accessibility": tab2,
                "cybersecurity": tab3,
                "lifecycle": tab4,
            }

            status_icons = {
                "pass": "✅",
                "fail": "❌",
                "partial": "⚠️",
                "manual": "👁️",
            }

            severity_colors = {
                "critical": "🔴",
                "major": "🟠",
                "minor": "🟡",
            }

            for domain, tab in domain_map.items():
                domain_findings = [f for f in findings if f["domain"] == domain]
                with tab:
                    for f in domain_findings:
                        icon = status_icons.get(f["status"], "")
                        sev = severity_colors.get(f["severity"], "")
                        with st.expander(
                            f"{icon} {sev} [{f['clause_id']}] {f['title']}"
                        ):
                            st.write(f"**Status:** {f['status'].upper()}")
                            st.write(f"**Severity:** {f['severity'].upper()}")
                            st.write(f"**Evidence:** {f['evidence']}")
                            st.write(f"**Fix:** {f['fix']}")
                            st.write(f"**Reference:** {f['reference']}")

            with st.expander("JSON report"):
                st.json(result.get("reports", {}).get("json", {}))

            html_report = result.get("reports", {}).get("html", "")
            if html_report:
                st.download_button(
                    "Download HTML report",
                    data=html_report,
                    file_name="gigw-audit-report.html",
                    mime="text/html",
                )
