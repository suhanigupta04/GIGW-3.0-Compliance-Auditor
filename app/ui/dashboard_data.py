from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.risk import enrich_finding_risk
from app.core.scoring import score_finding_records
from app.core.foundation_inventory import build_foundation_inventory
from app.engine.official_summary import build_official_88_clause_audit_summary


ACTIVE_AUDIT_STATUSES = {"queued", "starting", "running", "cancel_requested"}
STATUS_PRIORITY = {
    "fail": 5,
    "pass": 4,
    "not_applicable": 3,
    "partial": 2,
    "manual": 1,
    "not_checked": 0,
    "error": -1,
}


def _clause_sort_key(clause_id: Any) -> tuple[int, int, str]:
    value = str(clause_id or "")
    prefix = value[:1].upper()
    domain_order = {"Q": 0, "A": 1, "S": 2, "L": 3}.get(prefix, 9)
    try:
        numeric = int(value[1:])
    except ValueError:
        numeric = 999
    return domain_order, numeric, value


def _best_finding_for_clause(findings: list[dict[str, Any]]) -> dict[str, Any]:
    return max(
        findings,
        key=lambda finding: (
            STATUS_PRIORITY.get(str(finding.get("status") or "").lower(), -2),
            float(finding.get("confidence") or 0),
        ),
    )


def should_clear_selected_audit_on_url_change(
    previous_url_input: str | None,
    current_url_input: str | None,
    current_audit_id: str | None,
) -> bool:
    """Return whether an edited URL input should clear the displayed audit."""

    if not current_audit_id:
        return False
    previous = (previous_url_input or "").strip()
    current = (current_url_input or "").strip()
    if not current:
        return False
    if not previous:
        return True
    return previous != current


def should_clear_selected_audit_on_fresh_route(
    current_audit_id: str | None,
    query_audit_id: str | None,
) -> bool:
    """Return whether a clean route should drop a stale selected audit."""

    return bool(current_audit_id and not query_audit_id)


def score_for_display(json_report: dict[str, Any]) -> dict[str, Any]:
    """Return score fields with migration-safe fallbacks for older stored reports."""

    audit = json_report.get("audit") or {}
    score = dict(audit.get("score") or {})
    findings = [enrich_finding_risk(finding) for finding in json_report.get("findings") or []]
    if "tested_compliance_score" not in score and findings:
        return score_finding_records(findings)
    if "tested_compliance_score" in score and score.get("compliance_score") is None:
        score["compliance_score"] = score.get("tested_compliance_score")
    return score


def clause_rows_for_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for finding in findings:
        clause_id = str(finding.get("clause_id") or "UNKNOWN")
        grouped.setdefault(clause_id, []).append(finding)

    rows: list[dict[str, Any]] = []
    for clause_id in sorted(grouped, key=_clause_sort_key):
        finding = _best_finding_for_clause(grouped[clause_id])
        enriched = enrich_finding_risk(finding)
        locations = enriched.get("evidence_locations") or []
        pages = [
            str(location.get("page_url") or "")
            for location in locations
            if isinstance(location, dict) and location.get("page_url")
        ]
        rows.append(
            {
                "Clause": enriched.get("clause_id"),
                "Domain": enriched.get("domain"),
                "Status": str(enriched.get("status") or "").upper(),
                "Method": enriched.get("method"),
                "Confidence": enriched.get("confidence"),
                "Title": enriched.get("title"),
                "Evidence summary": enriched.get("evidence"),
                "Pages": "; ".join(dict.fromkeys(pages[:3])),
                "Finding records": len(grouped[clause_id]),
            }
        )
    return rows


def clause_ledger_rows_for_report(json_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the official-clause engine ledger as dashboard-safe rows."""

    ledger = json_report.get("audit_engine_ledger") or {}
    rows: list[dict[str, Any]] = []
    for row in ledger.get("rows") or []:
        if not isinstance(row, dict):
            continue
        rows.append(
            {
                "Clause": row.get("clause_id"),
                "Domain": row.get("domain"),
                "Decision state": row.get("decision_state"),
                "Method": row.get("primary_method"),
                "Implementation": row.get("implementation_status"),
                "Execution allowed": "yes" if row.get("execution_allowed") else "no",
                "Accepted findings": row.get("accepted_finding_count", 0),
                "Rejected findings": row.get("rejected_finding_count", 0),
                "AI ready": "yes" if row.get("ai_ready") else "no",
                "Evidence IDs": row.get("evidence_id_count", 0),
                "Missing channels": ", ".join(row.get("missing_evidence_channels") or []),
                "Title": row.get("title"),
            }
        )
    return rows


def decision_summary_for_report(json_report: dict[str, Any]) -> dict[str, Any]:
    """Return engine decision accounting with migration-safe fallbacks."""

    engine_assessment = json_report.get("engine_assessment") or {}
    decision_summary = dict(engine_assessment.get("decision_summary") or {})
    summary = json_report.get("summary") or {}
    engine_summary = summary.get("engine_assessment") or {}
    nested_summary = engine_summary.get("decision_summary") or {}
    for key, value in nested_summary.items():
        decision_summary.setdefault(key, value)
    decision_summary.setdefault(
        "official_clause_count",
        engine_summary.get("official_clause_count", 88),
    )
    decision_summary.setdefault(
        "accepted_final_judgement_clause_count",
        engine_summary.get("final_judgement_clause_count", 0),
    )
    decision_summary.setdefault(
        "bounded_observation_clause_count",
        engine_summary.get("bounded_observation_clause_count", 0),
    )
    decision_summary.setdefault(
        "rejected_clause_count",
        engine_summary.get("rejected_finding_count", 0),
    )
    decision_summary.setdefault(
        "decision_note",
        "Final scoring uses accepted final pass/fail judgements only.",
    )
    return decision_summary


def official_88_summary_for_report(json_report: dict[str, Any]) -> dict[str, Any]:
    """Return plain official-clause scoring facts for the dashboard."""

    official = json_report.get("official_88_clause_audit") or {}
    if official:
        return official
    ledger = json_report.get("audit_engine_ledger") or {}
    if ledger.get("rows"):
        return build_official_88_clause_audit_summary(ledger, score_for_display(json_report))
    score = score_for_display(json_report)
    return {
        "official_clause_count": score.get("catalog_clause_count", 88),
        "pass_count": score.get("passed", 0),
        "fail_count": score.get("failed", 0),
        "not_applicable_count": score.get("not_applicable", 0),
        "scored_pass_fail_clause_count": score.get("scored_checks", 0),
        "final_judged_clause_count": score.get("catalog_judged_clause_count", 0),
        "not_judged_clause_count": max(
            int(score.get("catalog_clause_count", 88))
            - int(score.get("catalog_judged_clause_count", 0)),
            0,
        ),
        "tested_clause_score": score.get("tested_compliance_score"),
        "full_gigw_score": score.get("final_gigw_score"),
        "full_score_available": bool(score.get("final_gigw_score_publishable")),
        "judgement_coverage_percent": score.get("catalog_judgement_coverage_percent", 0),
        "confirmed_pass_percent_of_all_clauses": (
            round((int(score.get("passed", 0)) / int(score.get("catalog_clause_count", 88))) * 100, 2)
            if int(score.get("catalog_clause_count", 88))
            else 0.0
        ),
        "plain_note": score.get("rating_note"),
        "clause_rows": [],
    }


def official_88_clause_rows_for_report(json_report: dict[str, Any]) -> list[dict[str, Any]]:
    official = json_report.get("official_88_clause_audit") or {}
    rows: list[dict[str, Any]] = []
    for row in sorted(
        official.get("clause_rows") or [],
        key=lambda item: _clause_sort_key(item.get("clause_id") if isinstance(item, dict) else ""),
    ):
        if not isinstance(row, dict):
            continue
        rows.append(
            {
                "Clause": row.get("clause_id"),
                "Domain": row.get("domain"),
                "Result": row.get("assessment_label")
                or str(row.get("assessment_result") or row.get("result") or "").replace("_", " ").title(),
                "Evidence basis": row.get("assessment_basis") or row.get("reason"),
                "Confidence": row.get("assessment_confidence"),
                "Evidence": row.get("evidence_count", 0),
                "Title": row.get("title"),
            }
        )
    return rows


def axe_rows_for_report(json_report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for analysis in json_report.get("external_accessibility_analyses") or []:
        for rule in analysis.get("rules") or []:
            if rule.get("status") not in {"violation", "incomplete"}:
                continue
            rows.append(
                {
                    "Page": rule.get("page_url"),
                    "Result": rule.get("status"),
                    "Impact": rule.get("impact"),
                    "axe rule": rule.get("rule_id"),
                    "GIGW clauses": ", ".join(rule.get("related_gigw_clauses") or []),
                    "Affected nodes": len(rule.get("nodes") or []),
                    "What it checks": rule.get("title"),
                }
            )
    return rows


def ai_summary_for_report(json_report: dict[str, Any]) -> dict[str, Any]:
    summary = json_report.get("summary") or {}
    task_plan = json_report.get("ai_task_plan") or {}
    execution = json_report.get("ai_execution") or {}
    readiness = json_report.get("ai_layer_readiness") or {}
    deployment = json_report.get("ai_model_deployment") or {}
    scoring_gate = json_report.get("ai_scoring_gate") or {}
    scoring_gate_validation = json_report.get("ai_scoring_gate_validation") or {}
    task_summary = summary.get("ai_task_plan") or task_plan.get("summary") or {}
    execution_summary = summary.get("ai_execution") or execution.get("summary") or {}
    readiness_summary = summary.get("ai_layer_readiness") or readiness.get("summary") or {}
    deployment_summary = summary.get("ai_model_deployment") or deployment.get("summary") or {}
    gate_summary = summary.get("ai_scoring_gate") or scoring_gate.get("summary") or {}
    return {
        "task_count": task_plan.get("task_count", task_summary.get("task_count", 0)),
        "ready_task_count": task_plan.get(
            "ready_task_count", task_summary.get("ready_task_count", 0)
        ),
        "blocked_task_count": task_plan.get(
            "blocked_task_count", task_summary.get("blocked_task_count", 0)
        ),
        "retrieval_grounded_task_count": task_summary.get("retrieval_grounded_task_count", 0),
        "nlp_judgement_task_count": task_summary.get("nlp_judgement_task_count", 0),
        "vlm_judgement_task_count": task_summary.get("vlm_judgement_task_count", 0),
        "browser_judgement_task_count": task_summary.get("browser_judgement_task_count", 0),
        "accessibility_mapping_task_count": task_summary.get("accessibility_mapping_task_count", 0),
        "document_judgement_task_count": task_summary.get("document_judgement_task_count", 0),
        "confidence_scoring_requested_count": task_summary.get(
            "confidence_scoring_requested_count", 0
        ),
        "fix_generation_requested_count": task_summary.get("fix_generation_requested_count", 0),
        "adapter_id": execution.get("adapter_id", "not available"),
        "accepted_finding_count": execution_summary.get("accepted_finding_count", 0),
        "abstention_count": execution_summary.get("abstention_count", 0),
        "rejected_output_count": execution_summary.get("rejected_output_count", 0),
        "skipped_task_count": execution_summary.get("skipped_task_count", 0),
        "ai_scoring_ready_layer_count": readiness_summary.get("scoring_ready_layer_count", 0),
        "ai_model_configured_layer_count": deployment_summary.get("configured_layer_count", 0),
        "ai_model_ready_layer_count": deployment_summary.get("ready_layer_count", 0),
        "ai_blocked_layer_ids": readiness_summary.get("blocked_layer_ids", []),
        "ai_readiness_note": readiness_summary.get("readiness_note"),
        "ai_model_deployment_note": deployment_summary.get("deployment_note"),
        "ai_scoring_accepted_finding_count": gate_summary.get(
            "scoring_accepted_ai_finding_count", 0
        ),
        "ai_scoring_blocked_finding_count": gate_summary.get("blocked_ai_finding_count", 0),
        "ai_scoring_gate_note": gate_summary.get("gate_note"),
        "ai_scoring_gate_valid": scoring_gate_validation.get("valid"),
        "ai_scoring_gate_error_count": scoring_gate_validation.get("error_count", 0),
        "task_policy": task_summary.get("task_policy"),
        "execution_note": execution_summary.get("execution_note"),
    }


def foundation_summary_for_dashboard() -> dict[str, Any]:
    inventory = build_foundation_inventory().to_dict()
    return {
        "valid": inventory.get("valid", False),
        "layer_count": (inventory.get("summary") or {}).get("layer_count", 0),
        "component_count": (inventory.get("summary") or {}).get("component_count", 0),
        "missing_required_component_count": (inventory.get("summary") or {}).get(
            "missing_required_component_count", 0
        ),
        "warning_count": (inventory.get("summary") or {}).get("warning_count", 0),
        "warnings": inventory.get("warnings") or [],
        "canonical_note": (inventory.get("summary") or {}).get("canonical_note"),
        "layers": inventory.get("layers") or [],
    }


def foundation_layer_rows_for_dashboard() -> list[dict[str, Any]]:
    summary = foundation_summary_for_dashboard()
    rows: list[dict[str, Any]] = []
    for layer in summary["layers"]:
        if not isinstance(layer, dict):
            continue
        rows.append(
            {
                "Layer": layer.get("layer_id"),
                "Purpose": layer.get("purpose"),
                "Components": layer.get("component_count", 0),
                "Missing required": len(layer.get("missing_required_component_ids") or []),
                "Valid": "yes" if layer.get("valid") else "no",
            }
        )
    return rows


def ai_layer_readiness_rows_for_report(json_report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    readiness = json_report.get("ai_layer_readiness") or {}
    for layer in (readiness.get("layers") or {}).values():
        if not isinstance(layer, dict):
            continue
        rows.append(
            {
                "Layer": layer.get("layer_id"),
                "Scoring ready": "yes" if layer.get("ready_for_scoring") else "no",
                "Runtime status": layer.get("runtime_status"),
                "Tasks": layer.get("task_count", 0),
                "Ready tasks": layer.get("ready_task_count", 0),
                "Blocked tasks": layer.get("blocked_task_count", 0),
                "Accepted AI findings": layer.get("accepted_finding_count", 0),
                "Abstentions": layer.get("abstention_count", 0),
                "Rejected outputs": layer.get("rejected_output_count", 0),
                "Required clauses": layer.get("required_clause_count", 0),
                "Blocking reasons": ", ".join(layer.get("blocking_reasons") or []),
            }
        )
    return rows


def ai_task_rows_for_report(json_report: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    task_plan = json_report.get("ai_task_plan") or {}
    for task in task_plan.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        processing_layers = task.get("processing_layers") or {}
        judgement = processing_layers.get("judgement") or {}
        retrieval = processing_layers.get("retrieval_grounding") or {}
        judgement_rubric = task.get("judgement_rubric") or {}
        rows.append(
            {
                "Clause": task.get("clause_id"),
                "Judgement layer": judgement.get("layer") or task.get("primary_method"),
                "Rubric": judgement_rubric.get("rubric_id"),
                "Retrieval grounding": "yes" if retrieval.get("enabled") else "no",
                "Ready": "yes" if task.get("ready_for_ai") else "no",
                "Evidence IDs": task.get("evidence_id_count", len(task.get("evidence_ids") or [])),
                "Visual inputs": task.get("visual_input_count", len(task.get("visual_inputs") or [])),
                "Allowed statuses": ", ".join(task.get("allowed_output_statuses") or []),
                "Blocked reasons": ", ".join(task.get("blocked_reasons") or []),
                "Retrieved clause": task.get("retrieved_primary_clause_id")
                or ((task.get("retrieval_context") or {}).get("primary_clause") or {}).get(
                    "clause_id"
                ),
                "Title": task.get("title"),
            }
        )
    return rows


def active_audit_id_from_runs(active_runs: list[Any]) -> str | None:
    if not active_runs:
        return None
    newest = max(
        active_runs,
        key=lambda run: str(getattr(run, "created_at", "") or ""),
    )
    return str(getattr(newest, "audit_id", "")) or None


def latest_audit_id_from_runs(runs: list[Any]) -> str | None:
    if not runs:
        return None
    latest = max(
        runs,
        key=lambda run: str(getattr(run, "created_at", "") or ""),
    )
    return str(getattr(latest, "audit_id", "")) or None


def progress_snapshot(
    events: list[dict[str, Any]],
    crawl_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    latest_event = events[-1] if events else {}
    latest_event_type = str(latest_event.get("event_type") or "")
    latest_metadata = latest_event.get("metadata") if isinstance(latest_event.get("metadata"), dict) else {}
    page_events = [
        event
        for event in events
        if event.get("event_type") == "crawl_page_crawled"
        and isinstance(event.get("metadata"), dict)
    ]
    latest_page_event = page_events[-1] if page_events else {}
    metadata = latest_page_event.get("metadata") or {}
    source = str(metadata.get("source") or "primary")
    phase_label = "Supplemental rendered-route crawl" if source == "rendered_link" else "Primary crawl"
    phase_completed = _safe_int(metadata.get("completed_pages"))
    phase_attempted = _safe_int(metadata.get("attempted_pages"))
    phase_max = max(_safe_int(metadata.get("max_pages")), phase_completed, 1)
    phase_waiting = _safe_int(metadata.get("queued_urls"))
    phase_unit = "pages"
    phase_waiting_label = "Pages waiting"
    progress_value = min(phase_completed / phase_max, 1.0)
    if progress_value >= 1.0 and latest_event_type != "finished":
        progress_value = 0.95

    stage_progress_floor = {
        "crawl_started": 0.02,
        "crawl_finished": 0.20,
        "language_target_crawl_started": 0.20,
        "language_target_crawl_finished": 0.22,
        "link_check_started": 0.22,
        "link_check_finished": 0.28,
        "security_probe_started": 0.30,
        "security_probe_finished": 0.35,
        "render_started": 0.40,
        "render_attempt_started": 0.42,
        "render_attempt_finished": 0.42,
        "render_skipped_after_environment_block": 0.62,
        "render_finished": 0.62,
        "rendered_seed_fallback_started": 0.36,
        "rendered_seed_fallback_finished": 0.39,
        "rendered_seed_fallback_failed": 0.39,
        "rendered_route_crawl_started": 0.63,
        "rendered_route_crawl_finished": 0.64,
        "soft_404_probe_started": 0.65,
        "soft_404_probe_finished": 0.68,
        "document_fetch_started": 0.70,
        "document_fetch_finished": 0.82,
        "ocr_readiness_checked": 0.84,
        "processing_engine_started": 0.86,
        "processing_engine_finished": 0.91,
        "report_build_started": 0.94,
        "report_build_finished": 0.96,
        "artifact_write_started": 0.98,
        "artifact_write_finished": 0.99,
        "finished": 1.0,
    }
    if latest_event_type == "render_started":
        phase_label = "Rendered browser capture"
        phase_completed = 0
        phase_attempted = _safe_int(latest_metadata.get("max_pages")) + _safe_int(latest_metadata.get("cross_browser_pages")) * 2
        phase_waiting = _safe_int(latest_metadata.get("max_pages"))
        phase_unit = "render targets"
        phase_waiting_label = "Targets planned"
    elif latest_event_type in {"render_attempt_started", "render_attempt_finished"}:
        phase_label = "Rendered browser capture"
        phase_completed = _safe_int(latest_metadata.get("completed_attempts"))
        phase_attempted = _safe_int(latest_metadata.get("planned_render_attempt_count")) or phase_completed or 1
        if latest_event_type == "render_attempt_started":
            phase_completed = min(phase_completed, phase_attempted)
        phase_waiting = max(phase_attempted - phase_completed, 0)
        phase_unit = "render attempts"
        phase_waiting_label = "Attempts remaining"
        progress_value = max(progress_value, min(0.42 + (phase_completed / max(phase_attempted, 1)) * 0.18, 0.61))
    elif latest_event_type == "render_skipped_after_environment_block":
        phase_label = "Rendered browser capture"
        phase_completed = _safe_int(latest_metadata.get("completed_attempts"))
        phase_attempted = _safe_int(latest_metadata.get("planned_render_attempt_count")) or phase_completed or 1
        phase_waiting = _safe_int(latest_metadata.get("remaining_attempt_count"))
        phase_unit = "render attempts"
        phase_waiting_label = "Skipped after runtime block"
    elif latest_event_type == "render_finished":
        phase_label = "Rendered browser capture"
        phase_completed = _safe_int(latest_metadata.get("captured_page_count"))
        phase_attempted = _safe_int(latest_metadata.get("planned_render_attempt_count")) or phase_completed
        phase_waiting = max(phase_attempted - phase_completed, 0)
        phase_unit = "render attempts"
        phase_waiting_label = "Attempts not completed"
    elif latest_event_type in {
        "rendered_seed_fallback_started",
        "rendered_seed_fallback_finished",
        "rendered_seed_fallback_failed",
    }:
        phase_label = "Browser seed recovery"
        phase_completed = 1 if latest_event_type != "rendered_seed_fallback_started" else 0
        phase_attempted = 1
        phase_waiting = 0 if phase_completed else 1
        phase_unit = "stage"
        phase_waiting_label = "Recovery waiting"
    elif latest_event_type == "document_fetch_started":
        phase_label = "Document evidence fetch"
        phase_completed = 0
        phase_attempted = _safe_int(latest_metadata.get("max_documents"))
        phase_waiting = phase_attempted
        phase_unit = "documents"
        phase_waiting_label = "Documents planned"
    elif latest_event_type == "document_fetch_finished":
        phase_label = "Document evidence fetch"
        phase_completed = _safe_int(latest_metadata.get("processed_count")) or _safe_int(latest_metadata.get("fetched_count"))
        phase_attempted = _safe_int(latest_metadata.get("planned_count")) or _safe_int(latest_metadata.get("attempted_count")) or phase_completed
        phase_waiting = _safe_int(latest_metadata.get("remaining_count"))
        phase_unit = "documents"
        phase_waiting_label = "Documents remaining"
    elif latest_event_type in {"language_target_crawl_started", "language_target_crawl_finished"}:
        phase_label = "Language-page acquisition"
        phase_completed = 1 if latest_event_type.endswith("finished") else 0
        phase_attempted = (
            _safe_int(latest_metadata.get("selected_target_count"))
            or _safe_int(latest_metadata.get("target_count"))
            or 1
        )
        phase_waiting = max(phase_attempted - phase_completed, 0)
        phase_unit = "stage"
        phase_waiting_label = "Targets waiting"
    elif latest_event_type in {"rendered_route_crawl_started", "rendered_route_crawl_finished"}:
        phase_label = "Rendered-route acquisition"
        phase_completed = _safe_int(latest_metadata.get("completed_page_count"))
        if latest_event_type.endswith("started"):
            phase_completed = 0
        phase_attempted = (
            _safe_int(latest_metadata.get("max_pages"))
            or _safe_int(latest_metadata.get("attempted_page_count"))
            or 1
        )
        phase_waiting = max(phase_attempted - phase_completed, 0)
        phase_unit = "pages"
        phase_waiting_label = "Routes waiting"
    elif latest_event_type in {"processing_engine_started", "processing_engine_finished"}:
        phase_label = "Clause processing engine"
        phase_completed = 1 if latest_event_type.endswith("finished") else 0
        phase_attempted = 1
        phase_waiting = 0 if phase_completed else 1
        phase_unit = "stage"
        phase_waiting_label = "Stage waiting"
    elif latest_event_type in {"report_build_started", "report_build_finished"}:
        phase_label = "Report build"
        phase_completed = 1 if latest_event_type.endswith("finished") else 0
        phase_attempted = 1
        phase_waiting = 0 if phase_completed else 1
        phase_unit = "stage"
        phase_waiting_label = "Stage waiting"
    elif latest_event_type == "artifact_write_started":
        phase_label = "Artifact storage"
        phase_completed = 0
        phase_attempted = (
            _safe_int(latest_metadata.get("document_count"))
            + _safe_int(latest_metadata.get("html_snapshot_count"))
            + _safe_int(latest_metadata.get("screenshot_count"))
            + _safe_int(latest_metadata.get("text_snapshot_count"))
        )
        phase_waiting = phase_attempted
        phase_unit = "artifacts"
        phase_waiting_label = "Artifacts planned"
    elif latest_event_type == "artifact_write_finished":
        phase_label = "Artifact storage"
        phase_completed = _safe_int(latest_metadata.get("file_count"))
        phase_attempted = phase_completed
        phase_waiting = _safe_int(latest_metadata.get("missing_artifact_count"))
        phase_unit = "artifacts"
        phase_waiting_label = "Missing artifacts"

    if latest_event_type in stage_progress_floor:
        progress_value = max(progress_value, stage_progress_floor[latest_event_type])

    completed_pages = [
        page
        for page in (crawl_snapshot or {}).get("pages") or []
        if isinstance(page, dict) and page.get("status") == "completed"
    ]
    crawl_config = (crawl_snapshot or {}).get("config") or {}
    recent_events = [
        {
            "created_at": event.get("created_at"),
            "event_type": event.get("event_type"),
            "message": event.get("message"),
        }
        for event in events[-12:]
    ]
    has_stage_progress = latest_event_type in stage_progress_floor
    return {
        "has_page_progress": bool(page_events or has_stage_progress),
        "latest_event_type": latest_event.get("event_type"),
        "latest_event_message": latest_event.get("message") or "",
        "phase_label": phase_label,
        "phase_completed_pages": phase_completed,
        "phase_attempted_pages": phase_attempted,
        "phase_max_pages": phase_max,
        "phase_waiting_pages": phase_waiting,
        "phase_unit": phase_unit,
        "phase_waiting_label": phase_waiting_label,
        "phase_progress_value": progress_value,
        "latest_page_url": metadata.get("final_url") or metadata.get("requested_url"),
        "primary_completed_pages": len(completed_pages),
        "primary_stop_reason": (crawl_snapshot or {}).get("stop_reason") or "running",
        "primary_max_pages": crawl_config.get("max_pages", "unknown"),
        "recent_events": recent_events,
    }


def run_duration_label(started_at: str | None, completed_at: str | None = None) -> str:
    if not started_at:
        return "Not started"
    start = _parse_datetime(started_at)
    if not start:
        return "Unknown"
    end = _parse_datetime(completed_at) if completed_at else datetime.now(UTC)
    if not end:
        return "Unknown"
    seconds = max(0, int((end - start).total_seconds()))
    minutes, remaining_seconds = divmod(seconds, 60)
    hours, remaining_minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {remaining_minutes}m"
    if minutes:
        return f"{minutes}m {remaining_seconds}s"
    return f"{remaining_seconds}s"


def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
