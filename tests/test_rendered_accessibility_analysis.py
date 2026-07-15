from app.accessibility.rendered_analysis import analyze_rendered_accessibility


def test_rendered_accessibility_analysis_passes_clean_rendered_evidence() -> None:
    analysis = analyze_rendered_accessibility(
        {
            "status": "completed",
            "language": "en",
            "headings": [{"level": 1, "text": "Portal"}],
            "landmarks": [{"tag": "main", "role": "main"}],
            "forms": [{"action": "/search", "unlabeled_control_count": 0}],
            "buttons": [{"text": "Search", "aria_label": None}],
            "images": [{"src": "/logo.png", "alt": "Logo"}],
            "console_messages": [],
            "page_errors": [],
            "dom_summary": {"document_language": "en"},
        }
    )

    assert analysis["status"] == "pass"
    assert analysis["summary"]["check_count"] == 8
    assert analysis["summary"]["fail_count"] == 0
    assert analysis["summary"]["warning_count"] == 0
    assert {check["check_id"] for check in analysis["checks"]} == {
        "RA01",
        "RA02",
        "RA03",
        "RA04",
        "RA05",
        "RA06",
        "RA07",
        "RA08",
    }


def test_rendered_accessibility_analysis_flags_evidence_backed_failures() -> None:
    analysis = analyze_rendered_accessibility(
        {
            "status": "completed",
            "language": None,
            "headings": [{"level": 2, "text": "Section"}, {"level": 4, "text": "Deep"}],
            "landmarks": [{"tag": "nav", "role": "navigation"}],
            "forms": [{"action": "/apply", "unlabeled_control_count": 2}],
            "buttons": [{"text": "", "aria_label": None}],
            "images": [{"src": "/banner.png", "alt": ""}],
            "console_messages": [{"type": "error", "text": "Hydration failed"}],
            "page_errors": ["TypeError: broken"],
            "dom_summary": {},
        }
    )

    assert analysis["status"] == "fail"
    assert analysis["summary"]["fail_count"] == 3
    assert analysis["summary"]["warning_count"] == 5
    failed_ids = {
        check["check_id"]
        for check in analysis["checks"]
        if check["status"] == "fail"
    }
    assert {"RA01", "RA05", "RA06"} == failed_ids
    image_check = next(check for check in analysis["checks"] if check["check_id"] == "RA07")
    assert image_check["status"] == "warning"
    runtime = next(check for check in analysis["checks"] if check["check_id"] == "RA08")
    assert runtime["status"] == "warning"


def test_rendered_accessibility_analysis_requires_completed_render() -> None:
    analysis = analyze_rendered_accessibility({"status": "timeout"})

    assert analysis["status"] == "not_checked"
    assert analysis["checks"] == []
    assert analysis["summary"]["not_checked_count"] == 1


def test_empty_alt_is_review_signal_not_automatic_failure() -> None:
    analysis = analyze_rendered_accessibility(
        {
            "status": "completed",
            "language": "en",
            "headings": [{"level": 1, "text": "Portal"}],
            "landmarks": [{"tag": "main", "role": "main"}],
            "forms": [],
            "buttons": [],
            "images": [{"src": "/decoration.png", "alt": ""}],
            "console_messages": [],
            "page_errors": [],
            "dom_summary": {"document_language": "en"},
        }
    )

    image_check = next(check for check in analysis["checks"] if check["check_id"] == "RA07")
    assert image_check["status"] == "warning"
    assert image_check["metadata"]["empty_alt_count"] == 1


def test_rendered_accessibility_checks_map_to_matching_official_clauses() -> None:
    analysis = analyze_rendered_accessibility(
        {
            "status": "completed",
            "language": None,
            "headings": [{"level": 2, "text": "Section"}, {"level": 4, "text": "Deep"}],
            "landmarks": [],
            "forms": [{"unlabeled_control_count": 1}],
            "buttons": [{"text": "", "aria_label": None}],
            "images": [],
            "console_messages": [{"type": "error", "text": "Boom"}],
            "page_errors": [],
            "dom_summary": {},
        }
    )

    by_id = {check["check_id"]: check for check in analysis["checks"]}
    assert by_id["RA01"]["related_gigw_clauses"] == ["A38"]
    assert by_id["RA02"]["related_gigw_clauses"] == ["A07", "A32"]
    assert by_id["RA03"]["related_gigw_clauses"] == ["A07", "A32"]
    assert by_id["RA04"]["related_gigw_clauses"] == ["A07"]
    assert by_id["RA05"]["related_gigw_clauses"] == ["A07", "A45", "A49"]
    assert by_id["RA06"]["related_gigw_clauses"] == ["A32", "A49"]
    assert by_id["RA08"]["related_gigw_clauses"] == ["L06"]
    assert by_id["RA02"]["status"] == "warning"
    assert by_id["RA03"]["status"] == "warning"
    assert by_id["RA04"]["status"] == "warning"
