from app.engine.executor import run_current_clause_executors


def test_clause_executor_runs_concrete_adapter_layers() -> None:
    findings, trace = run_current_clause_executors(
        {
            "audit_mode": "readiness",
            "crawl": {"status": "completed", "frontier_url_count": 0},
            "browser_evidence": {"status": "collected", "observations": []},
            "external_accessibility_analyses": [
                {
                    "engine": "axe-core",
                    "rules": [
                        {
                            "rule_id": "image-alt",
                            "engine": "axe-core",
                            "status": "violation",
                            "impact": "critical",
                            "page_url": "https://example.gov.in/",
                            "wcag_success_criteria": ["1.1.1"],
                            "related_gigw_clauses": ["A01"],
                            "nodes": [{"target": ["img.logo"]}],
                        }
                    ],
                }
            ],
            "security_evidence": {},
            "link_check": {"summary": {}},
        },
        seed_findings=[{"clause_id": "Q05", "status": "partial"}],
        audit_mode="readiness",
    )

    executed_layers = {layer["layer"] for layer in trace["executed_layers"]}
    by_clause = {finding["clause_id"]: finding for finding in findings}

    assert executed_layers == {"browser_evidence", "accessibility_engine", "acquired_evidence"}
    assert trace["seed_finding_count"] == 1
    assert trace["final_finding_count"] == len(findings)
    assert by_clause["A01"]["status"] == "fail"
    assert by_clause["A01"]["method"] == "accessibility_engine"
    assert "Q05" in by_clause


def test_clause_executor_records_missing_optional_inputs_without_crashing() -> None:
    findings, trace = run_current_clause_executors(
        {
            "audit_mode": "readiness",
            "crawl": {"status": "completed", "frontier_url_count": 0},
            "security_evidence": {},
            "link_check": {"summary": {}},
        },
        seed_findings=[],
        audit_mode="readiness",
    )

    skipped_layers = {layer["layer"]: layer for layer in trace["skipped_layers"]}

    assert "browser_evidence" in skipped_layers
    assert "accessibility_engine" in skipped_layers
    assert skipped_layers["browser_evidence"]["reason"] == "missing_input"
    assert trace["executed_layers"][0]["layer"] == "acquired_evidence"
    assert findings


def test_clause_executor_marks_complete_rendered_browser_scope() -> None:
    findings, _trace = run_current_clause_executors(
        {
            "audit_mode": "readiness",
            "crawl": {
                "status": "completed",
                "stop_reason": "queue_exhausted",
                "frontier_url_count": 0,
                "pages": [
                    {
                        "status": "completed",
                        "final_url": "https://example.gov.in/",
                        "signals": {"language": "en"},
                    }
                ],
            },
            "browser_evidence": {
                "status": "collected",
                "summary": {"unique_rendered_page_count": 1},
                "observations": [
                    {
                        "category": "responsive_layout",
                        "page_url": "https://example.gov.in/",
                        "status": "evidence_collected",
                        "signals": {
                            "responsive_snapshots": [
                                {
                                    "name": "narrow_320",
                                    "viewport": {"width": 320, "height": 640},
                                    "layout": {"horizontal_overflow": False},
                                }
                            ],
                            "overflow_viewports": [],
                        },
                    }
                ],
            },
            "security_evidence": {},
            "link_check": {"summary": {}},
        },
        seed_findings=[],
        audit_mode="readiness",
    )

    by_clause = {finding["clause_id"]: finding for finding in findings}

    assert by_clause["Q15"]["status"] == "pass"
    assert by_clause["A17"]["status"] == "pass"
    assert by_clause["L06"]["status"] == "pass"
