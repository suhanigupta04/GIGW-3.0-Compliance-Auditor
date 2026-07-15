from app.ui.finding_display import evidence_rows_for_finding, finding_detail_rows, finding_display_label


def test_manual_critical_finding_label_does_not_look_like_observed_failure() -> None:
    label = finding_display_label(
        {
            "clause_id": "Q01",
            "status": "manual",
            "severity": "critical",
            "title": "Government emblem/logo prominently displayed",
        }
    )

    assert label == "CHECK SEPARATELY [Q01] Government emblem/logo prominently displayed"
    assert "HIGH" not in label
    assert "CRITICAL" not in label
    assert "FAIL" not in label


def test_failed_critical_finding_label_keeps_observed_failure_context() -> None:
    label = finding_display_label(
        {
            "clause_id": "Q21",
            "status": "fail",
            "severity": "critical",
            "title": "Website uses an eligible government domain",
        }
    )

    assert label == "FAIL - OBSERVED CRITICAL FAILURE [Q21] Website uses an eligible government domain"


def test_detail_rows_keep_only_evidence_fields() -> None:
    rows = finding_detail_rows(
        {
            "clause_id": "Q01",
            "status": "manual",
            "severity": "critical",
            "title": "Government emblem/logo prominently displayed",
            "evidence": "Visual review required.",
            "fix": "Verify emblem placement.",
            "reference": "GIGW 3.0 Quality Guideline 1",
        }
    )

    assert rows["Observed risk"] == "Manual review pending"
    assert "Official importance" not in rows
    assert rows["Status"] == "MANUAL"


def test_evidence_rows_for_finding_maps_clause_linked_evidence() -> None:
    rows = evidence_rows_for_finding(
        {"clause_id": "Q05"},
        {
            "evidence_items": [
                {
                    "evidence_id": "ev_1",
                    "evidence_type": "html_signal",
                    "source_layer": "static_html",
                    "page_url": "https://example.gov.in/",
                    "key": "signals.has_last_updated",
                    "summary": "HTML signal has_last_updated = True.",
                    "confidence": 1.0,
                },
                {
                    "evidence_id": "ev_2",
                    "evidence_type": "finding_evidence",
                    "source_layer": "scanner",
                    "page_url": "https://example.gov.in/",
                    "key": "findings.Q05",
                    "summary": "Last updated date found.",
                    "confidence": 0.9,
                },
            ],
            "clause_evidence_links": [
                {
                    "clause_id": "Q05",
                    "evidence_ids": ["ev_2", "ev_1"],
                }
            ],
        },
    )

    assert [row["Evidence ID"] for row in rows] == ["ev_2", "ev_1"]
    assert rows[0]["Type"] == "finding_evidence"
    assert rows[1]["Key"] == "signals.has_last_updated"


def test_evidence_rows_for_finding_returns_empty_without_link() -> None:
    rows = evidence_rows_for_finding(
        {"clause_id": "Q99"},
        {
            "evidence_items": [{"evidence_id": "ev_1"}],
            "clause_evidence_links": [{"clause_id": "Q05", "evidence_ids": ["ev_1"]}],
        },
    )

    assert rows == []
