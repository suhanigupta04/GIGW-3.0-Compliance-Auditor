import streamlit as st

st.set_page_config(page_title="GIGW AuditAI", layout="wide")
st.title("🇮🇳 GIGW 3.0 Compliance Auditor")
st.caption("AI-powered pre-audit tool for Indian government websites")

url = st.text_input("Enter .gov.in URL", placeholder="https://india.gov.in")

if st.button("Run Audit", type="primary"):
    if not url.startswith("http"):
        st.error("Please enter a valid URL starting with https://")
    else:
        st.info(f"Audit queued for: {url}")
        st.json({
            "url": url,
            "status": "stub",
            "domains": {
                "quality": "pending",
                "accessibility": "pending",
                "cybersecurity": "pending",
                "lifecycle": "pending"
            }
        })