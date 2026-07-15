import os
import sys
import time

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from app.core.enums import AuditMode
from app.core.config import get_settings
from app.core.risk import enrich_finding_risk
from app.pipeline.input_validation import validate_audit_request
from app.pipeline.job_manager import AuditJobManager
from app.reports.html_report import build_html_report
from app.ui.dashboard_data import (
    ai_layer_readiness_rows_for_report,
    ai_summary_for_report,
    ai_task_rows_for_report,
    clause_ledger_rows_for_report,
    decision_summary_for_report,
    axe_rows_for_report,
    clause_rows_for_findings,
    foundation_layer_rows_for_dashboard,
    foundation_summary_for_dashboard,
    official_88_clause_rows_for_report,
    official_88_summary_for_report,
    progress_snapshot,
    run_duration_label,
    score_for_display,
    should_clear_selected_audit_on_fresh_route,
    should_clear_selected_audit_on_url_change,
)
from app.ui.finding_display import evidence_rows_for_finding, finding_detail_rows, finding_display_label


st.set_page_config(page_title="GIGW AuditAI", layout="wide", initial_sidebar_state="expanded")
st.markdown(
    """
    <style>
    [data-testid="stSidebar"] .stButton button {
        width: 100%;
        white-space: nowrap;
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("GIGW 3.0 Compliance Auditor")
st.caption("AI-driven GIGW 3.0 pre-audit tool for Indian government websites - NIC Internship Project")


@st.cache_resource
def get_job_manager() -> AuditJobManager:
    # Streamlit hot-reload can retain an AppSettings instance created before new
    # configuration fields were added, so keep migration-safe defaults here.
    settings = get_settings()
    return AuditJobManager(
        max_workers=int(getattr(settings, "job_max_workers", 2)),
        max_pending_jobs=int(getattr(settings, "job_max_pending", 10)),
        max_runtime_seconds=float(getattr(settings, "job_max_runtime_seconds", 2700.0)),
    )


manager = get_job_manager()
store = manager.audit_store


def selected_audit_id_from_query() -> str | None:
    query_value = st.query_params.get("audit_id")
    if isinstance(query_value, list):
        return str(query_value[0]) if query_value else None
    return str(query_value) if query_value else None


query_audit_id = selected_audit_id_from_query()
if query_audit_id:
    st.session_state["current_audit_id"] = query_audit_id
elif should_clear_selected_audit_on_fresh_route(
    st.session_state.get("current_audit_id"),
    query_audit_id,
):
    st.session_state.pop("current_audit_id", None)


def clear_selected_audit_when_url_changes() -> None:
    previous_url = st.session_state.get("last_audit_url_input")
    current_url = st.session_state.get("audit_url_input")
    if should_clear_selected_audit_on_url_change(
        previous_url,
        current_url,
        st.session_state.get("current_audit_id"),
    ):
        st.session_state.pop("current_audit_id", None)
        if "audit_id" in st.query_params:
            del st.query_params["audit_id"]
    st.session_state["last_audit_url_input"] = current_url


def render_running_progress(events: list[dict], crawl_snapshot: dict | None = None) -> None:
    snapshot = progress_snapshot(events, crawl_snapshot)
    if snapshot["latest_event_type"]:
        st.caption(
            "Latest backend event: "
            f"{snapshot['latest_event_type']} - {snapshot['latest_event_message']}"
        )
    if crawl_snapshot:
        st.caption(
            "Primary crawl checkpoint: "
            f"{snapshot['primary_completed_pages']} completed page(s), "
            f"stop reason: {snapshot['primary_stop_reason']}, "
            f"configured max pages: {snapshot['primary_max_pages']}."
        )
    if not snapshot["has_page_progress"]:
        st.info("The audit worker is queued or starting. Progress will appear after the first crawl event.")
        return
    phase_label = snapshot["phase_label"]
    phase_unit = snapshot.get("phase_unit", "pages")
    st.progress(snapshot["phase_progress_value"])
    col1, col2, col3 = st.columns(3)
    col1.metric(f"{phase_label} completed", f"{snapshot['phase_completed_pages']} {phase_unit}")
    col2.metric(f"{phase_label} attempted/planned", f"{snapshot['phase_attempted_pages']} {phase_unit}")
    col3.metric(snapshot.get("phase_waiting_label", "Waiting"), snapshot["phase_waiting_pages"])
    if snapshot["latest_page_url"]:
        st.caption(f"Latest page: {snapshot['latest_page_url']}")
    with st.expander("Recent backend events"):
        for event in snapshot["recent_events"]:
            st.write(f"{event.get('created_at')} | {event.get('event_type')} | {event.get('message')}")


def render_failed_audit(json_report: dict | None, html_report: str | None, error: str | None) -> None:
    html_report = _html_report_or_fallback(json_report, html_report)
    st.error(f"Audit failed: {error or 'No auditable page evidence was collected.'}")
    crawl = (json_report or {}).get("crawl") or {}
    acquisition_failure = (json_report or {}).get("acquisition_failure") or (
        (json_report or {}).get("summary") or {}
    ).get("acquisition_failure")
    if acquisition_failure:
        st.warning(
            "No compliance judgement was produced because the input acquisition layer did not collect "
            "any public HTML page evidence."
        )
        cols = st.columns(3)
        cols[0].metric("Completed HTML pages", acquisition_failure.get("completed_page_count", 0))
        cols[1].metric("Attempted pages", acquisition_failure.get("attempted_page_count", 0))
        cols[2].metric(
            "Browser recovery attempted",
            "yes" if acquisition_failure.get("recovery_attempted") else "no",
        )
        with st.expander("Acquisition failure diagnostics", expanded=True):
            st.json(acquisition_failure)
            page_status_counts = crawl.get("page_status_counts")
            if page_status_counts:
                st.write("Page status counts")
                st.json(page_status_counts)
            for page in crawl.get("pages") or []:
                if not isinstance(page, dict):
                    continue
                st.write(
                    {
                        "url": page.get("final_url") or page.get("requested_url"),
                        "status": page.get("status"),
                        "http_status_code": page.get("http_status_code"),
                        "error": page.get("error"),
                    }
                )
    if crawl.get("errors"):
        with st.expander("Crawler errors"):
            for crawl_error in crawl["errors"]:
                st.write(f"- {crawl_error}")
    if json_report:
        with st.expander("Technical JSON"):
            st.json(json_report)
    if html_report:
        st.download_button(
            "Download HTML report",
            data=html_report,
            file_name="gigw-audit-report-failed.html",
            mime="text/html",
        )


def render_audit_report(json_report: dict, html_report: str | None, audit_id: str | None = None) -> None:
    html_report = _html_report_or_fallback(json_report, html_report)
    audit = json_report.get("audit") or {}
    findings = [enrich_finding_risk(finding) for finding in json_report.get("findings") or []]
    score = score_for_display(json_report)
    summary = json_report.get("summary") or {}
    official_88 = official_88_summary_for_report(json_report)
    crawl = summary.get("crawl") or {}
    rendered = summary.get("rendered_pages") or {}
    documents = summary.get("documents") or {}
    links = summary.get("links") or {}
    accessibility_engine = summary.get("external_accessibility") or {}
    engine_assessment = summary.get("engine_assessment") or {}
    decision_summary = decision_summary_for_report(json_report)
    executor_registry = summary.get("clause_executor_registry") or {}
    ai_summary = ai_summary_for_report(json_report)
    evidence_graph = json_report.get("evidence_graph") or {}

    st.markdown("---")
    st.caption(f"Audit ID: {audit_id or audit.get('audit_id')}")
    st.subheader("GIGW compliance result")
    full_score = official_88.get("complete_public_score", official_88.get("full_gigw_score"))
    full_score_label = f"{full_score}%" if full_score is not None else "No score"
    col1, col2, col3, col4 = st.columns(4, gap="small")
    col1.metric("Compliance score", full_score_label)
    col2.metric(
        "Clauses accounted",
        f"{official_88.get('official_clause_count', 88)} / {official_88.get('official_clause_count', 88)}",
    )
    col3.metric("Passed", official_88.get("assessment_pass_count", official_88.get("pass_count", 0)))
    col4.metric("Failed", official_88.get("assessment_fail_count", official_88.get("fail_count", 0)))
    st.caption(
        official_88.get("plain_note")
        or "Complete public website score generated for all official clauses."
    )
    manual_required = official_88.get("assessment_manual_required_count", 0)
    not_scored = official_88.get("assessment_not_tested_count", 0)
    if manual_required or not_scored:
        st.caption(
            f"Not included in score: {manual_required} backend/manual evidence clause(s), "
            f"{not_scored} unsupported or partial-evidence clause(s)."
        )
    official_rows = official_88_clause_rows_for_report(json_report)
    if official_rows:
        with st.expander("Show all 88 clauses and what happened to each", expanded=False):
            st.dataframe(official_rows, use_container_width=True, hide_index=True)

    with st.expander("Technical engine accounting", expanded=False):
        engine1, engine2, engine3, engine4, engine5 = st.columns(5)
        engine1.metric("Input findings", engine_assessment.get("input_finding_count", 0))
        engine2.metric("Accepted findings", engine_assessment.get("accepted_finding_count", 0))
        engine3.metric("Rejected unsupported findings", engine_assessment.get("rejected_finding_count", 0))
        engine4.metric("Final judgement clauses", engine_assessment.get("final_judgement_clause_count", 0))
        engine5.metric(
            "Executable clause paths",
            f"{executor_registry.get('executable_clause_count', 0)} / {executor_registry.get('catalog_clause_count', 88)}",
        )
        if engine_assessment.get("engine_note"):
            st.caption(engine_assessment["engine_note"])
        if decision_summary.get("decision_note"):
            st.caption(decision_summary["decision_note"])
        if executor_registry.get("registry_note"):
            st.caption(executor_registry["registry_note"])
    clause_ledger_rows = clause_ledger_rows_for_report(json_report)
    if clause_ledger_rows:
        with st.expander("Official 88-clause engine ledger", expanded=False):
            st.dataframe(clause_ledger_rows, use_container_width=True, hide_index=True)

    foundation_summary = foundation_summary_for_dashboard()
    st.subheader("Project foundation account")
    foundation1, foundation2, foundation3, foundation4 = st.columns(4)
    foundation1.metric("Canonical layers", foundation_summary.get("layer_count", 0))
    foundation2.metric("Accounted components", foundation_summary.get("component_count", 0))
    foundation3.metric(
        "Missing required components",
        foundation_summary.get("missing_required_component_count", 0),
    )
    foundation4.metric("Hygiene warnings", foundation_summary.get("warning_count", 0))
    if foundation_summary.get("canonical_note"):
        st.caption(foundation_summary["canonical_note"])
    if foundation_summary.get("warnings"):
        with st.expander("Foundation hygiene warnings", expanded=False):
            for warning in foundation_summary["warnings"]:
                st.write(f"- {warning}")
    foundation_rows = foundation_layer_rows_for_dashboard()
    if foundation_rows:
        with st.expander("Canonical foundation layers", expanded=False):
            st.dataframe(foundation_rows, use_container_width=True, hide_index=True)

    st.subheader("AI audit layers")
    ai1, ai2, ai3, ai4, ai5 = st.columns(5)
    ai1.metric("AI tasks prepared", ai_summary.get("task_count", 0))
    ai2.metric("Ready AI tasks", ai_summary.get("ready_task_count", 0))
    ai3.metric("Retrieval-grounded", ai_summary.get("retrieval_grounded_task_count", 0))
    ai4.metric("NLP judgement tasks", ai_summary.get("nlp_judgement_task_count", 0))
    ai5.metric("VLM judgement tasks", ai_summary.get("vlm_judgement_task_count", 0))
    ai6, ai7, ai8, ai9, ai10 = st.columns(5)
    ai6.metric("Browser judgement tasks", ai_summary.get("browser_judgement_task_count", 0))
    ai7.metric("Accessibility mapping tasks", ai_summary.get("accessibility_mapping_task_count", 0))
    ai8.metric("Document judgement tasks", ai_summary.get("document_judgement_task_count", 0))
    ai9.metric("Validated AI findings", ai_summary.get("accepted_finding_count", 0))
    ai10.metric("Rejected model outputs", ai_summary.get("rejected_output_count", 0))
    readiness1, readiness2, readiness3, readiness4, readiness5 = st.columns(5)
    readiness1.metric(
        "AI layers scoring-ready",
        ai_summary.get("ai_scoring_ready_layer_count", 0),
    )
    readiness2.metric(
        "AI layers blocked by validation gate",
        len(ai_summary.get("ai_blocked_layer_ids") or []),
    )
    readiness3.metric(
        "AI findings allowed into scoring",
        ai_summary.get("ai_scoring_accepted_finding_count", 0),
    )
    readiness4.metric(
        "AI findings blocked from scoring",
        ai_summary.get("ai_scoring_blocked_finding_count", 0),
    )
    readiness5.metric(
        "AI gate integrity errors",
        ai_summary.get("ai_scoring_gate_error_count", 0),
    )
    st.caption(
        f"Adapter: {ai_summary.get('adapter_id', 'not available')}. "
        f"Skipped tasks: {ai_summary.get('skipped_task_count', 0)}. "
        f"Abstentions: {ai_summary.get('abstention_count', 0)}."
    )
    if ai_summary.get("task_policy"):
        st.caption(ai_summary["task_policy"])
    if ai_summary.get("execution_note"):
        st.caption(ai_summary["execution_note"])
    if ai_summary.get("ai_readiness_note"):
        st.caption(ai_summary["ai_readiness_note"])
    if ai_summary.get("ai_scoring_gate_note"):
        st.caption(ai_summary["ai_scoring_gate_note"])
    ai_readiness_rows = ai_layer_readiness_rows_for_report(json_report)
    if ai_readiness_rows:
        with st.expander("AI layer scoring readiness", expanded=False):
            st.dataframe(ai_readiness_rows, use_container_width=True, hide_index=True)
    ai_task_rows = ai_task_rows_for_report(json_report)
    if ai_task_rows:
        with st.expander("AI task packets prepared for clause analysis", expanded=False):
            st.dataframe(ai_task_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No AI task packets are attached to this audit report.")

    st.subheader("Audit scope")
    scope1, scope2, scope3, scope4, scope5 = st.columns(5)
    scope1.metric("Pages crawled", crawl.get("completed_pages", 0))
    scope2.metric("Rendered target pages", rendered.get("unique_completed_page_count", 0))
    scope3.metric("Documents inspected", documents.get("fetched_count", 0))
    scope4.metric("Links checked", links.get("checked_count", 0))
    scope5.metric("Broken links", links.get("broken_count", 0))
    st.caption(
        f"Browser render attempts: {rendered.get('render_attempt_count', 0)}. "
        "A target page may be attempted once per configured browser engine."
    )
    with st.expander("Acquisition diagnostics: why page counts may be low"):
        raw_crawl = json_report.get("crawl") or {}
        target_manifest = json_report.get("render_target_manifest") or {}
        visual_inputs = summary.get("visual_inputs") or {}
        crawl_config = raw_crawl.get("config") or {}
        if crawl.get("http_crawl_unavailable"):
            st.error(
                "Primary HTTP crawl did not collect HTML pages. The audit recovered browser-rendered "
                "seed-page evidence, so page coverage is limited until the HTTP/DNS/network issue is retried."
            )
        st.write(
            {
                "crawl_status": crawl.get("status"),
                "crawl_stop_reason": crawl.get("stop_reason"),
                "completed_pages": crawl.get("completed_pages", 0),
                "attempted_pages": crawl.get("attempted_pages", len(raw_crawl.get("pages") or [])),
                "discovered_urls": crawl.get("discovered_url_count", raw_crawl.get("discovered_url_count")),
                "frontier_urls_waiting": crawl.get("frontier_url_count", raw_crawl.get("frontier_url_count")),
                "configured_crawl_max_pages": crawl.get("max_pages", crawl_config.get("max_pages")),
                "configured_crawl_max_depth": crawl.get("max_depth", crawl_config.get("max_depth")),
                "skipped_url_count": crawl.get("skipped_urls", len(raw_crawl.get("skipped_urls") or [])),
                "crawl_error_count": crawl.get("errors", len(raw_crawl.get("errors") or [])),
                "render_target_count": target_manifest.get("target_count"),
                "render_unique_completed_pages": rendered.get("unique_completed_page_count", 0),
                "vlm_screenshot_inputs": visual_inputs.get("screenshot_input_count", 0),
            }
        )
        if crawl.get("error_samples"):
            st.write("Crawl error samples")
            st.dataframe(
                [{"error": error} for error in crawl.get("error_samples", [])],
                use_container_width=True,
                hide_index=True,
            )
        if crawl.get("failed_page_samples"):
            st.write("Failed page samples")
            st.dataframe(crawl.get("failed_page_samples", []), use_container_width=True, hide_index=True)
        if crawl.get("crawl_recovery"):
            st.write("Crawl recovery details")
            st.write(crawl.get("crawl_recovery"))
        if crawl.get("completed_pages", 0) <= 1:
            st.caption(
                "A one-page crawl usually means the fetched public page exposed no eligible "
                "same-site HTML links under the crawler rules, or remaining routes were blocked, "
                "filtered, JavaScript-only, timed out, or outside scope. Check skipped URLs and "
                "rendered-link discovery in the technical data before treating it as complete-site coverage."
            )
    if crawl.get("status") != "completed":
        st.warning(
            f"Crawl status: {crawl.get('status', 'unknown')}. "
            f"Stop reason: {crawl.get('stop_reason', 'unknown')}. "
            f"URLs still waiting: {crawl.get('frontier_url_count', 0)}."
        )

    st.subheader("axe-core accessibility evidence mapped to GIGW")
    axe1, axe2, axe3, axe4, axe5 = st.columns(5)
    axe1.metric("Browser captures tested by axe-core", accessibility_engine.get("completed_page_count", 0))
    axe2.metric("Violated rules", accessibility_engine.get("violation_count", 0))
    axe3.metric("Affected elements", accessibility_engine.get("violation_node_count", 0))
    axe4.metric("Incomplete axe rules", accessibility_engine.get("incomplete_count", 0))
    axe5.metric("GIGW clauses linked", accessibility_engine.get("related_clause_count", 0))
    axe_rows = axe_rows_for_report(json_report)
    if axe_rows:
        st.dataframe(axe_rows, use_container_width=True, hide_index=True)
    elif accessibility_engine.get("completed_page_count"):
        st.success("axe-core found no automatically detectable violations on the rendered pages tested.")
    else:
        st.info("No completed axe-core page results are available for this audit.")

    st.subheader("Clause-wise audit results")
    if findings:
        st.dataframe(clause_rows_for_findings(findings), use_container_width=True, hide_index=True)
    else:
        st.info("No clause findings were produced for this audit.")

    st.subheader("Clause findings")
    tabs = st.tabs(["Quality", "Accessibility", "Cybersecurity", "Lifecycle"])
    for domain, tab in zip(
        ("quality", "accessibility", "cybersecurity", "lifecycle"),
        tabs,
        strict=True,
    ):
        with tab:
            domain_findings = [finding for finding in findings if finding.get("domain") == domain]
            for finding in domain_findings:
                with st.expander(finding_display_label(finding)):
                    for label, value in finding_detail_rows(finding).items():
                        st.write(f"**{label}:** {value}")
                    evidence_rows = evidence_rows_for_finding(finding, evidence_graph)
                    if evidence_rows:
                        st.dataframe(evidence_rows, use_container_width=True, hide_index=True)

    with st.expander("Technical audit data"):
        st.json(json_report)
    if html_report:
        st.download_button(
            "Download HTML report",
            data=html_report,
            file_name="gigw-audit-report.html",
            mime="text/html",
        )


def _html_report_or_fallback(json_report: dict | None, html_report: str | None) -> str | None:
    """Return stored HTML, or regenerate it for older runs that only stored JSON."""

    if html_report:
        return html_report
    if not json_report:
        return None
    try:
        return build_html_report(json_report)
    except Exception:
        return None


with st.sidebar:
    st.subheader("Audit runs")
    active_runs = store.list_runs_by_status({"queued", "starting", "running", "cancel_requested"}, limit=50)
    active_count = len(active_runs)
    st.caption(f"Active or queued audits: {active_count} / {manager.max_pending_jobs}")
    if active_runs:
        with st.expander("Active queue", expanded=True):
            for active_run in active_runs:
                st.write(f"{active_run.status} | {active_run.requested_url}")
                if st.button(
                    "Cancel audit",
                    key=f"cancel_{active_run.audit_id}",
                    use_container_width=True,
                ):
                    manager.cancel(active_run.audit_id)
                    st.rerun()
                st.caption(active_run.audit_id)
        if st.button("Cancel all active audits", use_container_width=True):
            for active_run in active_runs:
                manager.cancel(active_run.audit_id)
            st.rerun()
    if st.session_state.get("current_audit_id") and st.button("Clear selected audit", use_container_width=True):
        st.session_state.pop("current_audit_id", None)
        if "audit_id" in st.query_params:
            del st.query_params["audit_id"]
        st.rerun()
    show_history = st.toggle("Show previous audit runs", value=True)
    if show_history:
        history_limit = st.selectbox("History count", [5, 10, 20, 50], index=1)
        for audit_run in store.list_runs(limit=history_limit):
            if st.button(
                f"{audit_run.status} | {audit_run.requested_url}",
                key=f"open_{audit_run.audit_id}",
                use_container_width=True,
            ):
                st.session_state["current_audit_id"] = audit_run.audit_id
                st.query_params["audit_id"] = audit_run.audit_id
                st.rerun()
            st.caption(audit_run.audit_id)


audit_mode = AuditMode.READINESS
st.caption("Audit profile: Complete GIGW audit")
if "last_audit_url_input" not in st.session_state:
    st.session_state["last_audit_url_input"] = ""
url = st.text_input(
    "Enter website URL",
    placeholder="https://www.india.gov.in/",
    key="audit_url_input",
    on_change=clear_selected_audit_when_url_changes,
)

if st.button("Run Audit", type="primary"):
    validation = validate_audit_request(url, audit_mode)
    if not validation.valid:
        st.error(validation.error or "Invalid audit URL.")
    else:
        try:
            job = manager.submit(validation.normalized_url, audit_mode=audit_mode)
        except RuntimeError as error:
            st.error(str(error))
        else:
            st.session_state["current_audit_id"] = job.audit_id
            st.query_params["audit_id"] = job.audit_id
            st.rerun()


current_audit_id = st.session_state.get("current_audit_id")
if current_audit_id:
    audit_run = store.get_run(current_audit_id)
    if not audit_run:
        st.warning("Selected audit run was not found.")
    elif audit_run.status in {"queued", "starting", "running", "cancel_requested"}:
        st.markdown("---")
        st.subheader("Current audit")
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Status", audit_run.status)
        col_b.metric("Elapsed", run_duration_label(audit_run.started_at))
        col_c.metric("Audit ID", audit_run.audit_id)
        st.caption(f"URL: {audit_run.requested_url}")
        render_running_progress(store.list_events(audit_run.audit_id), audit_run.crawl)
        if audit_run.status in {"queued", "starting", "running"} and st.button("Cancel audit"):
            manager.cancel(audit_run.audit_id)
            st.rerun()
        if st.button("Refresh"):
            st.rerun()
        time.sleep(3)
        st.rerun()
    elif audit_run.status in {"failed", "error"}:
        st.markdown("---")
        st.caption(
            f"Audit ID: {audit_run.audit_id} | URL: {audit_run.requested_url} | "
            f"Duration: {run_duration_label(audit_run.started_at, audit_run.completed_at)}"
        )
        render_failed_audit(audit_run.json_report, audit_run.html_report, audit_run.error)
    elif audit_run.json_report:
        st.caption(
            f"URL: {audit_run.requested_url} | "
            f"Duration: {run_duration_label(audit_run.started_at, audit_run.completed_at)}"
        )
        render_audit_report(audit_run.json_report, audit_run.html_report, audit_run.audit_id)
    else:
        st.warning("The audit finished without a stored report.")
else:
    st.info("Enter a website URL and run an audit, or select a previous audit from the sidebar.")
