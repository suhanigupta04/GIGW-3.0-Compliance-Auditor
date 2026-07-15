from app.engine.contracts import ExecutionDisposition
from app.engine.planner import build_audit_execution_plan
from app.evidence.graph import build_evidence_graph


def _graph() -> dict:
    return build_evidence_graph(
        {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "discovered_url_count": 1,
            "frontier_url_count": 0,
            "limits_reached": [],
            "page_status_counts": {"completed": 1},
            "robots": {"status": "loaded"},
            "sitemap_urls": [],
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {"title": "Example", "language": "en"},
                }
            ],
        },
        [],
        audit_url="https://example.gov.in/",
    )


def _audit_with_link_check(summary: dict, *, crawl_status: str = "completed") -> dict:
    return {
        "crawl": {
            "requested_url": "https://example.gov.in/",
            "status": crawl_status,
            "stop_reason": "queue_exhausted",
            "frontier_url_count": 0,
            "limits_reached": [],
            "page_status_counts": {"completed": 1},
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {"title": "Example", "language": "en"},
                }
            ],
        },
        "link_check": {
            "status": "completed",
            "summary": summary,
            "links": [
                {
                    "url": "https://example.gov.in/about",
                    "status": "ok" if not summary.get("broken_count") else "broken",
                    "source_pages": ["https://example.gov.in/"],
                    "http_status_code": 200 if not summary.get("broken_count") else 404,
                }
            ],
        },
    }


def _graph_for_audit(audit_result: dict) -> dict:
    return build_evidence_graph(
        audit_result.get("crawl"),
        [],
        link_check=audit_result.get("link_check"),
        audit_url="https://example.gov.in/",
    )


def _graph_with_findings(audit_result: dict, findings: list[dict]) -> dict:
    return build_evidence_graph(
        audit_result.get("crawl"),
        findings,
        browser_evidence=audit_result.get("browser_evidence"),
        audit_url="https://example.gov.in/",
    )


def _audit_with_pages(*signals: dict, crawl_exhausted: bool = True) -> dict:
    return {
        "crawl": {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "queue_exhausted" if crawl_exhausted else "max_pages_reached",
            "frontier_url_count": 0 if crawl_exhausted else 4,
            "limits_reached": [] if crawl_exhausted else ["max_pages"],
            "page_status_counts": {"completed": len(signals)},
            "pages": [
                {
                    "requested_url": f"https://example.gov.in/page-{index}",
                    "final_url": f"https://example.gov.in/page-{index}",
                    "status": "completed",
                    "signals": page_signals,
                }
                for index, page_signals in enumerate(signals, start=1)
            ],
        }
    }


def test_engine_planner_produces_one_grounded_plan_per_official_clause() -> None:
    plan = build_audit_execution_plan(
        {"crawl": {"pages": [{"status": "completed"}]}},
        _graph(),
    )

    assert plan.schema_version == "1.0"
    assert plan.clause_count == 88
    assert len(plan.clauses) == 88
    assert len({clause.clause_id for clause in plan.clauses}) == 88
    assert all(clause.official_statement for clause in plan.clauses)
    assert all(clause.reference for clause in plan.clauses)
    assert sum(plan.summary["disposition_counts"].values()) == 88


def test_engine_planner_does_not_treat_backend_required_clause_as_executable() -> None:
    plan = build_audit_execution_plan(
        {"crawl": {"pages": [{"status": "completed"}]}},
        _graph(),
    )
    backend_required = next(
        clause for clause in plan.clauses if clause.implementation_status == "backend_required"
    )

    assert backend_required.disposition == ExecutionDisposition.BACKEND_EVIDENCE_REQUIRED
    assert backend_required.execution_allowed is False
    assert backend_required.final_judgement_allowed is False


def test_engine_planner_keeps_partial_checker_limit_explicit() -> None:
    plan = build_audit_execution_plan(
        {
            "crawl": {"pages": [{"status": "completed"}]},
            "rendered_pages": [{"status": "completed", "text_sample": "Example"}],
        },
        _graph(),
    )
    partial = next(
        clause
        for clause in plan.clauses
        if clause.implementation_status == "partially_implemented"
    )

    assert any("covers only part" in limitation for limitation in partial.limitations)
    assert partial.disposition == ExecutionDisposition.LIMITED_CHECKER_COVERAGE
    assert partial.execution_allowed is True
    assert partial.final_judgement_allowed is False
    assert partial.allowed_final_statuses == []


def test_engine_planner_merges_multiple_evidence_links_for_same_clause() -> None:
    graph = _graph()
    graph["clause_evidence_links"] = [
        {
            "clause_id": "A38",
            "status": "partial",
            "evidence_ids": ["ev_browser"],
            "method": "browser_automation",
        },
        {
            "clause_id": "A38",
            "status": "supporting_pass_evidence",
            "evidence_ids": ["ev_axe", "ev_browser"],
            "method": "accessibility_engine",
        },
    ]

    plan = build_audit_execution_plan(
        {
            "crawl": {"pages": [{"status": "completed"}]},
            "rendered_pages": [{"status": "completed", "language": "en"}],
        },
        graph,
    )
    a38 = next(clause for clause in plan.clauses if clause.clause_id == "A38")

    assert a38.evidence_ids == ["ev_browser", "ev_axe"]


def test_engine_planner_allows_static_rule_checks_without_rendered_dom() -> None:
    audit = {
        "url": "https://example.gov.in/",
        "crawl": {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "queue_exhausted",
            "frontier_url_count": 0,
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {
                        "title": "Example",
                        "language": "en",
                        "last_updated_dates": [
                            {"raw_date": "22 June 2026", "normalized_date": "2026-06-22"}
                        ],
                    },
                }
            ],
        },
    }
    plan = build_audit_execution_plan(
        audit,
        build_evidence_graph(audit["crawl"], [], audit_url="https://example.gov.in/"),
    )
    clauses = {clause.clause_id: clause for clause in plan.clauses}

    for clause_id in ("Q05", "Q21", "A27", "A31", "A38"):
        clause = clauses[clause_id]
        assert clause.required_evidence_channels == ["public_crawl"]
        assert clause.execution_allowed is True
        assert clause.disposition == ExecutionDisposition.READY_FOR_CURRENT_CHECKER

    assert clauses["Q05"].final_judgement_allowed is True
    assert clauses["Q21"].final_judgement_allowed is True
    assert clauses["A27"].final_judgement_allowed is True
    assert clauses["A27"].allowed_final_statuses == ["fail"]
    assert clauses["A31"].final_judgement_allowed is False
    assert clauses["A31"].allowed_final_statuses == []
    assert clauses["A38"].final_judgement_allowed is True
    assert clauses["A38"].allowed_final_statuses == ["pass"]

    browser_only = clauses["Q15"]
    assert browser_only.execution_allowed is False
    assert browser_only.disposition == ExecutionDisposition.BLOCKED_MISSING_EVIDENCE


def test_engine_planner_allows_l07_final_judgement_for_complete_link_scope() -> None:
    audit = _audit_with_link_check(
        {
            "checked_count": 3,
            "broken_count": 0,
            "unverified_count": 0,
            "remaining_count": 0,
            "truncated_count": 0,
            "limit_reached": False,
        }
    )
    plan = build_audit_execution_plan(audit, _graph_for_audit(audit))
    l07 = next(clause for clause in plan.clauses if clause.clause_id == "L07")

    assert l07.implementation_status == "implemented"
    assert l07.required_evidence_channels == ["public_crawl", "passive_link_status"]
    assert l07.execution_allowed is True
    assert l07.final_judgement_allowed is True
    assert l07.allowed_final_statuses == ["pass", "fail"]


def test_engine_planner_allows_l07_final_fail_for_confirmed_broken_links() -> None:
    audit = _audit_with_link_check(
        {
            "checked_count": 3,
            "broken_count": 1,
            "unverified_count": 2,
            "remaining_count": 5,
            "truncated_count": 0,
            "limit_reached": False,
        }
    )
    plan = build_audit_execution_plan(audit, _graph_for_audit(audit))
    l07 = next(clause for clause in plan.clauses if clause.clause_id == "L07")

    assert l07.execution_allowed is True
    assert l07.final_judgement_allowed is True
    assert l07.allowed_final_statuses == ["fail"]


def test_engine_planner_blocks_l07_final_pass_when_link_scope_is_incomplete() -> None:
    audit = _audit_with_link_check(
        {
            "checked_count": 3,
            "broken_count": 0,
            "unverified_count": 1,
            "remaining_count": 0,
            "truncated_count": 0,
            "limit_reached": False,
        }
    )
    plan = build_audit_execution_plan(audit, _graph_for_audit(audit))
    l07 = next(clause for clause in plan.clauses if clause.clause_id == "L07")

    assert l07.execution_allowed is True
    assert l07.final_judgement_allowed is False
    assert l07.allowed_final_statuses == []
    assert any("Clause-specific final judgement gates" in item for item in l07.limitations)


def test_engine_planner_accepts_clause_linked_bounded_browser_evidence() -> None:
    audit = {
        "crawl": {
            "requested_url": "https://example.gov.in/",
            "status": "completed",
            "stop_reason": "max_pages_reached",
            "frontier_url_count": 10,
            "pages": [
                {
                    "requested_url": "https://example.gov.in/",
                    "final_url": "https://example.gov.in/",
                    "status": "completed",
                    "signals": {"title": "Example", "language": "en"},
                }
            ],
        },
        "browser_evidence": {
            "observations": [
                {
                    "category": "browser_scenario:keyboard",
                    "page_url": "https://example.gov.in/",
                    "status": "potential_gap_observed",
                }
            ]
        },
    }
    findings = [
        {
            "clause_id": "A10",
            "status": "partial",
            "confidence": 0.75,
            "method": "browser",
            "automation_level": "ai_assisted",
            "reference": "GIGW 3.0 Accessibility Guideline 10",
            "evidence": "Keyboard interaction evidence was collected but is not enough for final judgement.",
            "evidence_locations": [
                {"page_url": "https://example.gov.in/", "selector": "body"}
            ],
        }
    ]

    plan = build_audit_execution_plan(audit, _graph_with_findings(audit, findings))
    a10 = next(clause for clause in plan.clauses if clause.clause_id == "A10")

    assert a10.execution_allowed is True
    assert a10.final_judgement_allowed is False
    assert a10.allowed_final_statuses == []
    assert a10.evidence_ids


def test_engine_planner_allows_q13_pass_for_complete_clean_cross_engine_scope() -> None:
    audit = _audit_with_pages({"language": "en"})
    observations = [
        {
            "category": "browser_engine_coverage",
            "status": "evidence_collected",
            "signals": {"browser_engine": "chromium"},
        },
        {
            "category": "browser_engine_coverage",
            "status": "evidence_collected",
            "signals": {"browser_engine": "firefox"},
        },
        {
            "category": "cross_engine_comparison",
            "status": "evidence_collected",
            "signals": {
                "completed_engines": ["chromium", "firefox"],
                "difference_count": 0,
            },
        },
        {
            "category": "regional_text_rendering",
            "status": "not_applicable_observed",
            "signals": {"potential_gap_sample_count": 0},
        },
    ]
    audit["browser_evidence"] = {
        "summary": {
            "completed_crawl_page_count": 1,
            "crawl_scope_exhausted": True,
            "all_completed_crawl_pages_rendered": True,
        },
        "observations": observations,
    }
    sample_audit = _audit_with_pages({"language": "en"})
    sample_audit["browser_evidence"] = {
        "summary": {
            "completed_crawl_page_count": 1,
            "crawl_scope_exhausted": False,
            "all_completed_crawl_pages_rendered": False,
        },
        "observations": observations,
    }

    complete_q13 = next(
        clause
        for clause in build_audit_execution_plan(audit, _graph_for_audit(audit)).clauses
        if clause.clause_id == "Q13"
    )
    sample_q13 = next(
        clause
        for clause in build_audit_execution_plan(
            sample_audit,
            _graph_for_audit(sample_audit),
        ).clauses
        if clause.clause_id == "Q13"
    )

    assert complete_q13.allowed_final_statuses == ["pass"]
    assert sample_q13.allowed_final_statuses == []


def test_engine_planner_allows_direct_axe_pass_for_mapped_clause() -> None:
    audit = _audit_with_pages({"title": "Example", "language": "en"})
    audit["rendered_pages"] = [
        {
            "status": "completed",
            "final_url": "https://example.gov.in/",
            "text_sample": "Example page",
            "accessibility_snapshot": {"role": "WebArea", "name": "Example"},
        }
    ]
    audit["external_accessibility_analyses"] = [
        {
            "page_url": "https://example.gov.in/",
            "rules": [
                {
                    "rule_id": "aria-required-attr",
                    "status": "pass",
                    "related_gigw_clauses": ["A14"],
                    "nodes": [],
                }
            ],
        }
    ]

    graph = build_evidence_graph(
        audit.get("crawl"),
        [],
        rendered_pages=audit["rendered_pages"],
        external_accessibility_analyses=audit["external_accessibility_analyses"],
        audit_url="https://example.gov.in/",
    )
    plan = build_audit_execution_plan(audit, graph)
    a14 = next(clause for clause in plan.clauses if clause.clause_id == "A14")

    assert a14.final_judgement_allowed is True
    assert a14.allowed_final_statuses == ["pass"]


def test_engine_planner_does_not_allow_generic_axe_pass_as_whole_clause_pass() -> None:
    audit = _audit_with_pages({"title": "Example", "language": "en"})
    audit["external_accessibility_analyses"] = [
        {
            "page_url": "https://example.gov.in/",
            "rules": [
                {
                    "rule_id": "image-alt",
                    "status": "pass",
                    "related_gigw_clauses": ["A01"],
                    "nodes": [],
                }
            ],
        }
    ]

    plan = build_audit_execution_plan(audit, _graph_for_audit(audit))
    a01 = next(clause for clause in plan.clauses if clause.clause_id == "A01")

    assert "pass" not in a01.allowed_final_statuses


def test_engine_planner_allows_a27_final_pass_only_for_clean_exhausted_scope() -> None:
    audit = _audit_with_pages(
        {"has_skip_navigation": True, "skip_navigation_target_valid": True, "language": "en"},
        {"has_skip_navigation": True, "skip_navigation_target_valid": True, "language": "en"},
    )
    plan = build_audit_execution_plan(audit, _graph_for_audit(audit))
    a27 = next(clause for clause in plan.clauses if clause.clause_id == "A27")

    assert a27.final_judgement_allowed is True
    assert a27.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_a27_final_fail_when_skip_link_is_missing() -> None:
    audit = _audit_with_pages(
        {"has_skip_navigation": True, "skip_navigation_target_valid": True, "language": "en"},
        {"has_skip_navigation": False, "skip_navigation_target_valid": False, "language": "en"},
    )
    plan = build_audit_execution_plan(audit, _graph_for_audit(audit))
    a27 = next(clause for clause in plan.clauses if clause.clause_id == "A27")

    assert a27.execution_allowed is True
    assert a27.final_judgement_allowed is True
    assert a27.allowed_final_statuses == ["fail"]


def test_engine_planner_allows_a31_pass_or_fail_only_when_scope_exhausted() -> None:
    pass_audit = _audit_with_pages(
        {"has_search": True, "has_sitemap_link": True, "has_nav": True, "link_count": 4, "language": "en"}
    )
    fail_audit = _audit_with_pages(
        {"has_search": True, "has_sitemap_link": False, "has_nav": False, "link_count": 1, "language": "en"}
    )
    incomplete_audit = _audit_with_pages(
        {"has_search": True, "has_sitemap_link": True, "has_nav": True, "link_count": 4, "language": "en"},
        crawl_exhausted=False,
    )

    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "A31"
    )
    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A31"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "A31"
    )

    assert pass_clause.allowed_final_statuses == ["pass"]
    assert fail_clause.allowed_final_statuses == ["fail"]
    assert incomplete_clause.allowed_final_statuses == []


def test_engine_planner_allows_a32_final_failure_for_direct_heading_label_gaps_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "heading_structure": {"h1_count": 0, "level_skip_count": 1},
            "headings": [{"level": 2, "text": ""}],
            "form_controls_missing_labels": 0,
        }
    )
    structural_review_audit = _audit_with_pages(
        {
            "heading_structure": {"h1_count": 0, "level_skip_count": 1},
            "headings": [{"level": 3, "text": "Apply"}],
            "form_controls_missing_labels": 0,
        }
    )
    rendered_fail_audit = _audit_with_pages(
        {
            "heading_structure": {"h1_count": 1, "level_skip_count": 0},
            "headings": [{"level": 1, "text": "Services"}],
            "form_controls_missing_labels": 0,
        }
    )
    rendered_fail_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA06",
                "status": "fail",
                "related_gigw_clauses": ["A32", "A49"],
            }
        ]
    }
    rendered_warning_audit = _audit_with_pages(
        {
            "heading_structure": {"h1_count": 1, "level_skip_count": 0},
            "headings": [{"level": 1, "text": "Services"}],
            "form_controls_missing_labels": 0,
        }
    )
    rendered_warning_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA03",
                "status": "warning",
                "related_gigw_clauses": ["A07", "A32"],
            }
        ]
    }
    rendered_pass_audit = _audit_with_pages(
        {
            "heading_structure": {"h1_count": 1, "level_skip_count": 0},
            "headings": [{"level": 1, "text": "Services"}],
            "form_controls_missing_labels": 0,
        }
    )
    rendered_pass_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA02",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A32"],
            }
        ]
    }
    rendered_pass_capped_audit = _audit_with_pages(
        {
            "heading_structure": {"h1_count": 1, "level_skip_count": 0},
            "headings": [{"level": 1, "text": "Services"}],
            "form_controls_missing_labels": 0,
        },
        crawl_exhausted=False,
    )
    rendered_pass_capped_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA02",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A32"],
            }
        ]
    }

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A32"
    )
    rendered_fail_clause = next(
        clause
        for clause in build_audit_execution_plan(
            rendered_fail_audit,
            _graph_for_audit(rendered_fail_audit),
        ).clauses
        if clause.clause_id == "A32"
    )
    structural_clause = next(
        clause
        for clause in build_audit_execution_plan(
            structural_review_audit,
            _graph_for_audit(structural_review_audit),
        ).clauses
        if clause.clause_id == "A32"
    )
    rendered_warning_clause = next(
        clause
        for clause in build_audit_execution_plan(
            rendered_warning_audit,
            _graph_for_audit(rendered_warning_audit),
        ).clauses
        if clause.clause_id == "A32"
    )
    rendered_pass_clause = next(
        clause
        for clause in build_audit_execution_plan(
            rendered_pass_audit,
            _graph_for_audit(rendered_pass_audit),
        ).clauses
        if clause.clause_id == "A32"
    )
    rendered_pass_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            rendered_pass_capped_audit,
            _graph_for_audit(rendered_pass_capped_audit),
        ).clauses
        if clause.clause_id == "A32"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert rendered_fail_clause.allowed_final_statuses == ["fail"]
    assert structural_clause.allowed_final_statuses == []
    assert rendered_warning_clause.allowed_final_statuses == []
    assert rendered_pass_clause.allowed_final_statuses == ["pass"]
    assert rendered_pass_capped_clause.allowed_final_statuses == []


def test_engine_planner_allows_a38_fail_on_missing_language_and_pass_on_clean_exhausted_scope() -> None:
    fail_audit = _audit_with_pages({"language": ""})
    pass_audit = _audit_with_pages({"language": "en"}, {"language": "hi"})
    incomplete_audit = _audit_with_pages({"language": "en"}, crawl_exhausted=False)

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A38"
    )
    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "A38"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "A38"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_clause.allowed_final_statuses == ["pass"]
    assert incomplete_clause.allowed_final_statuses == []


def test_engine_planner_allows_a28_final_statuses_only_for_confirmed_title_evidence() -> None:
    fail_audit = _audit_with_pages({"title": ""})
    pass_audit = _audit_with_pages({"title": "Home Services"}, {"title": "Contact Office"})
    duplicate_audit = _audit_with_pages({"title": "Department"}, {"title": "Department"})
    incomplete_audit = _audit_with_pages({"title": "Home Services"}, crawl_exhausted=False)

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A28"
    )
    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "A28"
    )
    duplicate_clause = next(
        clause
        for clause in build_audit_execution_plan(
            duplicate_audit,
            _graph_for_audit(duplicate_audit),
        ).clauses
        if clause.clause_id == "A28"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "A28"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_clause.allowed_final_statuses == ["pass"]
    assert duplicate_clause.allowed_final_statuses == []
    assert incomplete_clause.allowed_final_statuses == []


def test_engine_planner_allows_a30_final_failure_for_unnamed_links_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "generic_link_count": 0,
            "unnamed_link_count": 1,
            "unnamed_links": [{"href": "/empty", "text": ""}],
        }
    )
    generic_review_audit = _audit_with_pages(
        {
            "generic_link_count": 1,
            "generic_links": [{"href": "/notice", "text": "Read more"}],
            "unnamed_link_count": 0,
        }
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A30"
    )
    generic_clause = next(
        clause
        for clause in build_audit_execution_plan(
            generic_review_audit,
            _graph_for_audit(generic_review_audit),
        ).clauses
        if clause.clause_id == "A30"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert generic_clause.allowed_final_statuses == ["fail"]


def test_engine_planner_allows_a42_final_failure_for_reordered_repeated_navigation() -> None:
    fail_audit = _audit_with_pages(
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
                {"href": "/help", "text": "Help"},
            ],
        },
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/contact", "text": "Contact"},
                {"href": "/services", "text": "Services"},
                {"href": "/help", "text": "Help"},
            ],
        },
    )
    clean_capped_audit = _audit_with_pages(
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ],
        },
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ],
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A42"
    )
    clean_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_capped_audit,
            _graph_for_audit(clean_capped_audit),
        ).clauses
        if clause.clause_id == "A42"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_capped_clause.allowed_final_statuses == []


def test_engine_planner_allows_a45_pass_fail_and_not_applicable_when_form_scope_is_known() -> None:
    fail_audit = _audit_with_pages(
        {
            "form_count": 1,
            "form_control_count": 2,
            "form_controls_missing_labels": 1,
            "forms": [{"input_count": 2, "controls_missing_labels": 1}],
        }
    )
    pass_audit = _audit_with_pages(
        {
            "form_count": 1,
            "form_control_count": 2,
            "form_controls_missing_labels": 0,
            "forms": [{"input_count": 2, "controls_missing_labels": 0}],
        }
    )
    not_applicable_audit = _audit_with_pages(
        {
            "form_count": 0,
            "form_control_count": 0,
            "form_controls_missing_labels": 0,
            "forms": [],
        }
    )
    incomplete_audit = _audit_with_pages(
        {
            "form_count": 1,
            "form_control_count": 2,
            "form_controls_missing_labels": 0,
            "forms": [{"input_count": 2, "controls_missing_labels": 0}],
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A45"
    )
    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "A45"
    )
    not_applicable_clause = next(
        clause
        for clause in build_audit_execution_plan(
            not_applicable_audit,
            _graph_for_audit(not_applicable_audit),
        ).clauses
        if clause.clause_id == "A45"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "A45"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_clause.allowed_final_statuses == ["pass"]
    assert not_applicable_clause.allowed_final_statuses == ["not_applicable"]
    assert incomplete_clause.allowed_final_statuses == []


def test_engine_planner_allows_q06_download_metadata_pass_fail_and_not_applicable() -> None:
    fail_audit = _audit_with_pages(
        {
            "file_links": [
                {
                    "href": "/docs/form.pdf",
                    "text": "Form",
                    "extension": "pdf",
                    "size_text": "",
                    "usage_instruction_present": False,
                }
            ]
        }
    )
    pass_audit = _audit_with_pages(
        {
            "file_links": [
                {
                    "href": "/docs/form.pdf",
                    "text": "Form",
                    "extension": "pdf",
                    "size_text": "2 MB",
                    "usage_instruction_present": True,
                }
            ]
        }
    )
    not_applicable_audit = _audit_with_pages({"file_links": []})
    incomplete_audit = _audit_with_pages(
        {
            "file_links": [
                {
                    "href": "/docs/form.pdf",
                    "text": "Form",
                    "extension": "pdf",
                    "size_text": "2 MB",
                    "usage_instruction_present": True,
                }
            ]
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q06"
    )
    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "Q06"
    )
    not_applicable_clause = next(
        clause
        for clause in build_audit_execution_plan(
            not_applicable_audit,
            _graph_for_audit(not_applicable_audit),
        ).clauses
        if clause.clause_id == "Q06"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "Q06"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_clause.allowed_final_statuses == ["pass"]
    assert not_applicable_clause.allowed_final_statuses == ["not_applicable"]
    assert incomplete_clause.allowed_final_statuses == []


def test_engine_planner_allows_q19_table_markup_final_statuses_only_with_engine_rules() -> None:
    fail_audit = _audit_with_pages({"table_count": 1})
    fail_audit["external_accessibility_analyses"] = [
        {"rules": [{"rule_id": "td-has-header", "status": "violation"}]}
    ]
    pass_audit = _audit_with_pages({"table_count": 1})
    pass_audit["external_accessibility_analyses"] = [
        {"rules": [{"rule_id": "td-has-header", "status": "pass"}]}
    ]
    not_applicable_audit = _audit_with_pages({"table_count": 0})
    not_applicable_audit["external_accessibility_analyses"] = [
        {"rules": [{"rule_id": "td-has-header", "status": "pass"}]}
    ]
    incomplete_rule_audit = _audit_with_pages({"table_count": 1})
    incomplete_rule_audit["external_accessibility_analyses"] = [
        {"rules": [{"rule_id": "td-has-header", "status": "incomplete"}]}
    ]
    no_rule_audit = _audit_with_pages({"table_count": 1})

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q19"
    )
    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "Q19"
    )
    not_applicable_clause = next(
        clause
        for clause in build_audit_execution_plan(
            not_applicable_audit,
            _graph_for_audit(not_applicable_audit),
        ).clauses
        if clause.clause_id == "Q19"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_rule_audit,
            _graph_for_audit(incomplete_rule_audit),
        ).clauses
        if clause.clause_id == "Q19"
    )
    no_rule_clause = next(
        clause
        for clause in build_audit_execution_plan(no_rule_audit, _graph_for_audit(no_rule_audit)).clauses
        if clause.clause_id == "Q19"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_clause.allowed_final_statuses == ["pass"]
    assert not_applicable_clause.allowed_final_statuses == ["not_applicable"]
    assert incomplete_clause.allowed_final_statuses == []
    assert no_rule_clause.allowed_final_statuses == []


def test_engine_planner_allows_q08_lifecycle_statuses_from_expiry_and_archive_evidence() -> None:
    fail_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["tender"]},
            "visible_text_sample": "Tender notice. Last date: 01 January 2026. Apply online.",
        }
    )
    fail_audit["audit_date"] = "2026-06-29"
    pass_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["tender"]},
            "visible_text_sample": "Tender notice. Last date: 01 January 2027. Apply online.",
        },
        {
            "page_classification": {"page_types": ["news"]},
            "visible_text_sample": "Archived notice. Last date: 01 January 2026. This item is closed.",
        },
    )
    pass_audit["audit_date"] = "2026-06-29"
    missing_expiry_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["news"]},
            "visible_text_sample": "News item about a department event.",
        }
    )
    not_applicable_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "visible_text_sample": "Home page.",
        }
    )
    incomplete_scope_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["tender"]},
            "visible_text_sample": "Tender notice. Last date: 01 January 2027. Apply online.",
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q08"
    )
    pass_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_audit, _graph_for_audit(pass_audit)).clauses
        if clause.clause_id == "Q08"
    )
    missing_expiry_clause = next(
        clause
        for clause in build_audit_execution_plan(
            missing_expiry_audit,
            _graph_for_audit(missing_expiry_audit),
        ).clauses
        if clause.clause_id == "Q08"
    )
    not_applicable_clause = next(
        clause
        for clause in build_audit_execution_plan(
            not_applicable_audit,
            _graph_for_audit(not_applicable_audit),
        ).clauses
        if clause.clause_id == "Q08"
    )
    incomplete_scope_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_scope_audit,
            _graph_for_audit(incomplete_scope_audit),
        ).clauses
        if clause.clause_id == "Q08"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_clause.allowed_final_statuses == ["pass"]
    assert missing_expiry_clause.allowed_final_statuses == []
    assert not_applicable_clause.allowed_final_statuses == ["not_applicable"]
    assert incomplete_scope_clause.allowed_final_statuses == []


def test_engine_planner_allows_a01_final_failure_only_for_missing_alt_attributes() -> None:
    fail_audit = _audit_with_pages({"image_count": 2, "images_missing_alt": 1})
    clean_audit = _audit_with_pages({"image_count": 2, "images_missing_alt": 0})
    no_image_audit = _audit_with_pages({"image_count": 0, "images_missing_alt": 0})

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A01"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "A01"
    )
    no_image_clause = next(
        clause
        for clause in build_audit_execution_plan(no_image_audit, _graph_for_audit(no_image_audit)).clauses
        if clause.clause_id == "A01"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == ["pass"]
    assert no_image_clause.allowed_final_statuses == []


def test_engine_planner_allows_q12_final_failure_only_for_confirmed_homepage_link_gaps() -> None:
    missing_link_audit = _audit_with_pages(
        {"page_classification": {"page_types": ["homepage"]}, "links": []}
    )
    wrong_target_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "links": [{"href": "https://www.india.gov.in/", "text": "National Portal"}],
        }
    )
    clean_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "links": [
                {
                    "href": "https://www.india.gov.in/",
                    "text": "National Portal",
                    "target": "_blank",
                }
            ],
        }
    )
    rendered_visible_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "links": [
                {
                    "href": "https://www.india.gov.in/",
                    "text": "National Portal",
                    "target": "_blank",
                }
            ],
        }
    )
    rendered_visible_audit["rendered_pages"] = [
        {
            "status": "completed",
            "requested_url": "https://example.gov.in/page-1",
            "final_url": "https://example.gov.in/page-1",
            "links": [
                {
                    "href": "https://www.india.gov.in/",
                    "text": "National Portal",
                    "target": "_blank",
                    "visible": True,
                    "in_viewport": True,
                    "rect": {"x": 20, "y": 20, "width": 150, "height": 24},
                }
            ],
        }
    ]

    missing_clause = next(
        clause
        for clause in build_audit_execution_plan(
            missing_link_audit,
            _graph_for_audit(missing_link_audit),
        ).clauses
        if clause.clause_id == "Q12"
    )
    wrong_target_clause = next(
        clause
        for clause in build_audit_execution_plan(
            wrong_target_audit,
            _graph_for_audit(wrong_target_audit),
        ).clauses
        if clause.clause_id == "Q12"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "Q12"
    )
    rendered_visible_clause = next(
        clause
        for clause in build_audit_execution_plan(
            rendered_visible_audit,
            _graph_for_audit(rendered_visible_audit),
        ).clauses
        if clause.clause_id == "Q12"
    )

    assert missing_clause.allowed_final_statuses == ["fail"]
    assert wrong_target_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == []
    assert rendered_visible_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_a49_final_failure_only_for_static_name_gaps() -> None:
    fail_audit = _audit_with_pages(
        {
            "form_controls_missing_labels": 1,
            "iframes_missing_accessible_name_count": 1,
            "svg_missing_accessible_text_count": 0,
        }
    )
    clean_audit = _audit_with_pages(
        {
            "form_controls_missing_labels": 0,
            "iframes_missing_accessible_name_count": 0,
            "svg_missing_accessible_text_count": 0,
        }
    )
    rendered_fail_audit = _audit_with_pages(
        {
            "form_controls_missing_labels": 0,
            "iframes_missing_accessible_name_count": 0,
            "svg_missing_accessible_text_count": 0,
        }
    )
    rendered_fail_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA06",
                "status": "fail",
                "related_gigw_clauses": ["A32", "A49"],
            }
        ]
    }
    clean_exhausted_audit = _audit_with_pages(
        {
            "form_controls_missing_labels": 0,
            "iframes_missing_accessible_name_count": 0,
            "svg_missing_accessible_text_count": 0,
        }
    )
    clean_exhausted_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA05",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A45", "A49"],
            }
        ]
    }
    clean_capped_audit = _audit_with_pages(
        {
            "form_controls_missing_labels": 0,
            "iframes_missing_accessible_name_count": 0,
            "svg_missing_accessible_text_count": 0,
        },
        crawl_exhausted=False,
    )
    clean_capped_audit["accessibility_analysis"] = {
        "checks": [
            {
                "check_id": "RA05",
                "status": "pass",
                "related_gigw_clauses": ["A07", "A45", "A49"],
            }
        ]
    }

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A49"
    )
    rendered_fail_clause = next(
        clause
        for clause in build_audit_execution_plan(
            rendered_fail_audit,
            _graph_for_audit(rendered_fail_audit),
        ).clauses
        if clause.clause_id == "A49"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "A49"
    )
    clean_exhausted_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_exhausted_audit,
            _graph_for_audit(clean_exhausted_audit),
        ).clauses
        if clause.clause_id == "A49"
    )
    clean_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_capped_audit,
            _graph_for_audit(clean_capped_audit),
        ).clauses
        if clause.clause_id == "A49"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert rendered_fail_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == []
    assert clean_exhausted_clause.allowed_final_statuses == ["pass"]
    assert clean_capped_clause.allowed_final_statuses == []


def test_engine_planner_allows_a13_final_failure_only_for_uncontrolled_autoplay_audio() -> None:
    fail_audit = _audit_with_pages(
        {
            "media_elements": [
                {"tag": "audio", "autoplay": True, "controls": False, "muted": False}
            ]
        }
    )
    controlled_audit = _audit_with_pages(
        {
            "media_elements": [
                {"tag": "audio", "autoplay": True, "controls": True, "muted": False}
            ]
        }
    )
    clean_exhausted_audit = _audit_with_pages(
        {
            "media_elements": [
                {"tag": "audio", "autoplay": False, "controls": False, "muted": False}
            ]
        }
    )
    clean_capped_audit = _audit_with_pages(
        {
            "media_elements": [
                {"tag": "audio", "autoplay": False, "controls": False, "muted": False}
            ]
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A13"
    )
    controlled_clause = next(
        clause
        for clause in build_audit_execution_plan(
            controlled_audit,
            _graph_for_audit(controlled_audit),
        ).clauses
        if clause.clause_id == "A13"
    )
    clean_exhausted_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_exhausted_audit,
            _graph_for_audit(clean_exhausted_audit),
        ).clauses
        if clause.clause_id == "A13"
    )
    clean_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_capped_audit,
            _graph_for_audit(clean_capped_audit),
        ).clauses
        if clause.clause_id == "A13"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert controlled_clause.allowed_final_statuses == []
    assert clean_exhausted_clause.allowed_final_statuses == ["pass"]
    assert clean_capped_clause.allowed_final_statuses == []


def test_engine_planner_allows_a44_final_failure_for_undescribed_invalid_controls_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "forms": [
                {
                    "input_count": 2,
                    "invalid_control_count": 2,
                    "described_control_count": 1,
                }
            ]
        }
    )
    clean_static_audit = _audit_with_pages(
        {
            "forms": [
                {
                    "input_count": 2,
                    "invalid_control_count": 0,
                    "described_control_count": 0,
                }
            ]
        }
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A44"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_static_audit,
            _graph_for_audit(clean_static_audit),
        ).clauses
        if clause.clause_id == "A44"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == []


def test_engine_planner_allows_q17_final_failure_for_missing_required_metadata_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "title": "Services",
            "language": "en",
            "meta_description": "",
            "meta_keywords": "",
        }
    )
    clean_exhausted_audit = _audit_with_pages(
        {
            "title": "Services",
            "language": "en",
            "meta_description": "Official service page",
            "meta_keywords": "services, citizens",
        }
    )
    clean_capped_audit = _audit_with_pages(
        {
            "title": "Services",
            "language": "en",
            "meta_description": "Official service page",
            "meta_keywords": "services, citizens",
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q17"
    )
    clean_exhausted_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_exhausted_audit,
            _graph_for_audit(clean_exhausted_audit),
        ).clauses
        if clause.clause_id == "Q17"
    )
    clean_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_capped_audit,
            _graph_for_audit(clean_capped_audit),
        ).clauses
        if clause.clause_id == "Q17"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_exhausted_clause.allowed_final_statuses == ["pass"]
    assert clean_capped_clause.allowed_final_statuses == []


def test_engine_planner_allows_q07_final_failure_for_direct_attribute_gaps_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["recruitment"]},
            "title": "Recruitment Notice",
            "language": "en",
            "visible_text_sample": "Recruitment notice for posts. Apply online.",
        }
    )
    clean_exhausted_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["recruitment"]},
            "title": "Recruitment Notice",
            "language": "en",
            "visible_text_sample": "Purpose, procedure to apply, eligibility and last date are clearly listed.",
        }
    )
    clean_capped_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["recruitment"]},
            "title": "Recruitment Notice",
            "language": "en",
            "visible_text_sample": "Purpose, procedure to apply, eligibility and last date are clearly listed.",
        },
        crawl_exhausted=False,
    )
    not_applicable_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "title": "Home",
            "language": "en",
        }
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q07"
    )
    clean_exhausted_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_exhausted_audit,
            _graph_for_audit(clean_exhausted_audit),
        ).clauses
        if clause.clause_id == "Q07"
    )
    clean_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_capped_audit,
            _graph_for_audit(clean_capped_audit),
        ).clauses
        if clause.clause_id == "Q07"
    )
    not_applicable_clause = next(
        clause
        for clause in build_audit_execution_plan(
            not_applicable_audit,
            _graph_for_audit(not_applicable_audit),
        ).clauses
        if clause.clause_id == "Q07"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_exhausted_clause.allowed_final_statuses == ["pass"]
    assert clean_capped_clause.allowed_final_statuses == []
    assert not_applicable_clause.allowed_final_statuses == ["not_applicable"]


def test_engine_planner_allows_q18_final_failure_for_direct_minimum_content_gaps_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "title": "Untitled",
            "has_contact_link": True,
        }
    )
    missing_home_link_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["services"]},
            "title": "Citizen Services",
            "has_contact_link": True,
            "links": [{"href": "#main", "text": "Skip"}],
        }
    )
    clean_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["services"]},
            "title": "Citizen Services",
            "has_contact_link": True,
            "links": [{"href": "/", "text": "Home"}],
        }
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q18"
    )
    missing_home_clause = next(
        clause
        for clause in build_audit_execution_plan(
            missing_home_link_audit,
            _graph_for_audit(missing_home_link_audit),
        ).clauses
        if clause.clause_id == "Q18"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "Q18"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert missing_home_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_q24_final_failure_for_exhausted_scope_without_social_links() -> None:
    fail_audit = _audit_with_pages({"social_link_count": 0})
    incomplete_audit = _audit_with_pages({"social_link_count": 0}, crawl_exhausted=False)
    candidate_audit = _audit_with_pages({"social_link_count": 1})

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q24"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "Q24"
    )
    candidate_clause = next(
        clause
        for clause in build_audit_execution_plan(candidate_audit, _graph_for_audit(candidate_audit)).clauses
        if clause.clause_id == "Q24"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert incomplete_clause.allowed_final_statuses == []
    assert candidate_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_q25_final_failure_for_concrete_language_markers_only() -> None:
    fail_audit = _audit_with_pages({"visible_text_sample": "Lorem ipsum sample text!!!!"})
    clean_audit = _audit_with_pages({"visible_text_sample": "Official services are available for citizens."})

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "Q25"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "Q25"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_l08_final_failure_for_confirmed_placeholder_pages_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "title": "Coming Soon",
            "word_count": 12,
            "under_construction_indicators": ["coming soon"],
        }
    )
    ambiguous_audit = _audit_with_pages(
        {
            "title": "Road Construction Updates",
            "word_count": 300,
            "under_construction_indicators": ["under construction"],
        }
    )
    clean_audit = _audit_with_pages({"under_construction_indicators": []})

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "L08"
    )
    ambiguous_clause = next(
        clause
        for clause in build_audit_execution_plan(
            ambiguous_audit,
            _graph_for_audit(ambiguous_audit),
        ).clauses
        if clause.clause_id == "L08"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "L08"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert ambiguous_clause.allowed_final_statuses == []
    assert clean_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_l10_final_failure_for_unicode_junk_markers_only() -> None:
    fail_audit = _audit_with_pages(
        {
            "hindi_content_present": True,
            "language_link_count": 1,
            "visible_text_sample": "\u00e0\u00a4\u00b9\u00e0\u00a4\u00bf\u00e0\u00a4\u00a8",
        }
    )
    clean_language_audit = _audit_with_pages(
        {
            "hindi_content_present": True,
            "language_link_count": 1,
            "visible_text_sample": "\u0939\u093f\u0928\u094d\u0926\u0940",
        }
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "L10"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_language_audit,
            _graph_for_audit(clean_language_audit),
        ).clauses
        if clause.clause_id == "L10"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_a42_pass_only_for_clean_exhausted_navigation_order() -> None:
    fail_audit = _audit_with_pages(
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ]
        },
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/contact", "text": "Contact"},
                {"href": "/services", "text": "Services"},
            ]
        },
    )
    clean_exhausted_audit = _audit_with_pages(
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ]
        },
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ]
        },
    )
    clean_capped_audit = _audit_with_pages(
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ]
        },
        {
            "links": [
                {"href": "/", "text": "Home"},
                {"href": "/services", "text": "Services"},
                {"href": "/contact", "text": "Contact"},
            ]
        },
        crawl_exhausted=False,
    )

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A42"
    )
    clean_exhausted_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_exhausted_audit,
            _graph_for_audit(clean_exhausted_audit),
        ).clauses
        if clause.clause_id == "A42"
    )
    clean_capped_clause = next(
        clause
        for clause in build_audit_execution_plan(
            clean_capped_audit,
            _graph_for_audit(clean_capped_audit),
        ).clauses
        if clause.clause_id == "A42"
    )

    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_exhausted_clause.allowed_final_statuses == ["pass"]
    assert clean_capped_clause.allowed_final_statuses == []


def test_engine_planner_allows_public_absence_failures_for_observed_homepage_or_page() -> None:
    exhausted_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "links": [{"href": "/services", "text": "Services"}],
        }
    )
    incomplete_audit = _audit_with_pages(
        {
            "page_classification": {"page_types": ["homepage"]},
            "links": [{"href": "/services", "text": "Services"}],
        },
        crawl_exhausted=False,
    )

    exhausted_clauses = {
        clause.clause_id: clause
        for clause in build_audit_execution_plan(exhausted_audit, _graph_for_audit(exhausted_audit)).clauses
    }
    incomplete_clauses = {
        clause.clause_id: clause
        for clause in build_audit_execution_plan(incomplete_audit, _graph_for_audit(incomplete_audit)).clauses
    }

    for clause_id in ("Q09", "Q10", "Q11", "Q14"):
        assert exhausted_clauses[clause_id].implementation_status == "implemented"
        assert exhausted_clauses[clause_id].allowed_final_statuses == ["fail"]
        assert incomplete_clauses[clause_id].allowed_final_statuses == ["fail"]


def test_engine_planner_allows_accessibility_engine_final_failure_only_for_mapped_violations() -> None:
    fail_audit = _audit_with_pages({"language": "en"})
    fail_audit["rendered_pages"] = [{"status": "completed"}]
    fail_audit["external_accessibility_analyses"] = [
        {"rules": [{"rule_id": "color-contrast", "status": "violation", "related_gigw_clauses": ["A14"]}]}
    ]
    incomplete_audit = _audit_with_pages({"language": "en"})
    incomplete_audit["rendered_pages"] = [{"status": "completed"}]
    incomplete_audit["external_accessibility_analyses"] = [
        {"rules": [{"rule_id": "color-contrast", "status": "incomplete", "related_gigw_clauses": ["A14"]}]}
    ]

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A14"
    )
    incomplete_clause = next(
        clause
        for clause in build_audit_execution_plan(
            incomplete_audit,
            _graph_for_audit(incomplete_audit),
        ).clauses
        if clause.clause_id == "A14"
    )

    assert fail_clause.implementation_status == "implemented"
    assert fail_clause.allowed_final_statuses == ["fail"]
    assert incomplete_clause.allowed_final_statuses == []


def test_engine_planner_allows_browser_final_failures_and_tested_scope_passes() -> None:
    fail_audit = _audit_with_pages({"language": "en"})
    fail_audit["rendered_pages"] = [{"status": "completed"}]
    fail_audit["browser_evidence"] = {
        "observations": [
            {
                "category": "browser_scenario:text_resize_200",
                "status": "potential_gap_observed",
                "signals": {"layout": {"horizontal_overflow": True, "visible_text_length": 100}},
            }
        ]
    }
    clean_audit = _audit_with_pages({"language": "en"})
    clean_audit["rendered_pages"] = [{"status": "completed"}]
    clean_audit["browser_evidence"] = {
        "observations": [
            {
                "category": "browser_scenario:text_resize_200",
                "status": "evidence_collected",
                "signals": {"layout": {"horizontal_overflow": False, "visible_text_length": 100}},
            }
        ]
    }

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "A15"
    )
    clean_clause = next(
        clause
        for clause in build_audit_execution_plan(clean_audit, _graph_for_audit(clean_audit)).clauses
        if clause.clause_id == "A15"
    )

    assert fail_clause.implementation_status == "implemented"
    assert fail_clause.allowed_final_statuses == ["fail"]
    assert clean_clause.allowed_final_statuses == ["pass"]


def test_engine_planner_allows_browser_final_failure_when_finding_evidence_is_linked() -> None:
    audit = _audit_with_pages({"language": "en"})
    audit["rendered_pages"] = [{"status": "completed"}]
    audit["browser_evidence"] = {
        "observations": [
            {
                "category": "responsive_layout",
                "page_url": "https://example.gov.in/page-1",
                "status": "potential_gap_observed",
                "signals": {"overflow_viewports": ["mobile"]},
            }
        ]
    }
    findings = [
        {
            "clause_id": "Q15",
            "status": "fail",
            "reference": "GIGW 3.0 Quality Guideline 15",
            "confidence": 0.88,
            "evidence": "Horizontal overflow was observed on a rendered page.",
            "evidence_locations": [
                {
                    "page_url": "https://example.gov.in/page-1",
                    "evidence_type": "browser_observation",
                    "signal": "responsive_layout",
                }
            ],
        }
    ]

    q15 = next(
        clause
        for clause in build_audit_execution_plan(
            audit,
            _graph_with_findings(audit, findings),
        ).clauses
        if clause.clause_id == "Q15"
    )

    assert q15.execution_allowed is True
    assert q15.final_judgement_allowed is True
    assert q15.allowed_final_statuses == ["fail"]
    assert q15.evidence_ids


def test_engine_planner_allows_complete_scope_responsive_passes_only() -> None:
    complete_audit = _audit_with_pages({"language": "en"})
    complete_audit["browser_evidence"] = {
        "summary": {
            "crawl_scope_exhausted": True,
            "all_completed_crawl_pages_rendered": True,
        },
        "observations": [
            {
                "category": "responsive_layout",
                "page_url": "https://example.gov.in/page-1",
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
    }
    sample_audit = _audit_with_pages({"language": "en"})
    sample_audit["browser_evidence"] = {
        "summary": {
            "crawl_scope_exhausted": False,
            "all_completed_crawl_pages_rendered": False,
        },
        "observations": [
            {
                "category": "responsive_layout",
                "page_url": "https://example.gov.in/page-1",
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
    }

    complete_by_clause = {
        clause.clause_id: clause
        for clause in build_audit_execution_plan(
            complete_audit,
            _graph_for_audit(complete_audit),
        ).clauses
    }
    sample_by_clause = {
        clause.clause_id: clause
        for clause in build_audit_execution_plan(
            sample_audit,
            _graph_for_audit(sample_audit),
        ).clauses
    }

    assert complete_by_clause["Q15"].allowed_final_statuses == ["pass"]
    assert complete_by_clause["A17"].allowed_final_statuses == ["pass"]
    assert complete_by_clause["L06"].allowed_final_statuses == ["pass"]
    assert sample_by_clause["Q15"].allowed_final_statuses == []
    assert sample_by_clause["A17"].allowed_final_statuses == []
    assert sample_by_clause["L06"].allowed_final_statuses == []


def test_engine_planner_allows_s02_final_failure_for_plain_http_url_only() -> None:
    fail_audit = _audit_with_pages({"language": "en"})
    fail_audit["url"] = "http://example.gov.in/"
    pass_like_audit = _audit_with_pages({"language": "en"})
    pass_like_audit["url"] = "https://example.gov.in/"

    fail_clause = next(
        clause
        for clause in build_audit_execution_plan(fail_audit, _graph_for_audit(fail_audit)).clauses
        if clause.clause_id == "S02"
    )
    pass_like_clause = next(
        clause
        for clause in build_audit_execution_plan(pass_like_audit, _graph_for_audit(pass_like_audit)).clauses
        if clause.clause_id == "S02"
    )

    assert fail_clause.implementation_status == "implemented"
    assert fail_clause.allowed_final_statuses == ["fail"]
    assert pass_like_clause.allowed_final_statuses == []
