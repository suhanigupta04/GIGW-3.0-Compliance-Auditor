from app.core.enums import AuditMode
from scripts.run_complete_audit import build_cli_summary, run_cli


def _completed_result() -> dict:
    return {
        "status": "completed",
        "audit_id": "audit-123",
        "url": "https://example.gov.in/final",
        "crawl": {
            "status": "partial",
            "stop_reason": "max_pages_reached",
            "discovered_url_count": 12,
            "errors": [{"url": "https://example.gov.in/error"}],
            "pages": [
                {"status": "completed"},
                {"status": "completed"},
                {"status": "timeout"},
            ],
        },
        "artifact_manifest": {
            "artifact_root": "data/audit_artifacts/audit-123",
            "html_snapshots": [{}, {}],
            "text_snapshots": [{}],
            "screenshots": [{}, {}, {}],
            "documents": [{}],
            "files": {
                "json_report": "reports/gigw-audit-report.json",
                "html_report": "reports/gigw-audit-report.html",
            },
        },
    }


def test_build_cli_summary_is_bounded_and_preserves_artifact_locations() -> None:
    summary = build_cli_summary("https://example.gov.in/", _completed_result())

    assert summary["status"] == "completed"
    assert summary["requested_url"] == "https://example.gov.in/"
    assert summary["final_url"] == "https://example.gov.in/final"
    assert summary["crawl"]["completed_pages"] == 2
    assert summary["crawl"]["attempted_pages"] == 3
    assert summary["crawl"]["errors"] == 1
    assert summary["artifacts"]["screenshot_count"] == 3
    assert summary["artifacts"]["integrity"]["valid"] is False
    assert summary["artifacts"]["integrity"]["missing_count"] == 2
    assert summary["report_files"]["html_report"] == "reports/gigw-audit-report.html"
    assert "pages" not in summary["crawl"]


def test_run_cli_rejects_invalid_input_before_audit(monkeypatch, capsys) -> None:
    called = False

    def fake_run_complete_audit(*args, **kwargs):
        nonlocal called
        called = True
        return _completed_result()

    monkeypatch.setattr("scripts.run_complete_audit.run_complete_audit", fake_run_complete_audit)

    exit_code = run_cli(["not-a-url"])
    output = capsys.readouterr()

    assert exit_code == 2
    assert called is False
    assert '"status": "invalid_request"' in output.out
    assert output.err == ""


def test_run_cli_invokes_complete_audit_and_returns_summary(monkeypatch, capsys) -> None:
    captured = {}

    def fake_run_complete_audit(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return _completed_result()

    monkeypatch.setattr("scripts.run_complete_audit.run_complete_audit", fake_run_complete_audit)

    exit_code = run_cli(
        [
            "https://example.gov.in/",
            "--audit-mode",
            "official_pre_audit",
            "--output-dir",
            "reports",
        ]
    )
    output = capsys.readouterr()

    assert exit_code == 0
    assert captured["url"] == "https://example.gov.in/"
    assert captured["audit_mode"] == AuditMode.OFFICIAL_PRE_AUDIT
    assert str(captured["output_dir"]) == "reports"
    assert "Starting complete audit" in output.err
    assert '"audit_id": "audit-123"' in output.out


def test_run_cli_returns_failure_exit_code_for_failed_audit(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        "scripts.run_complete_audit.run_complete_audit",
        lambda *args, **kwargs: {
            "status": "failed",
            "url": "https://example.gov.in/",
            "error": "Target did not return auditable evidence.",
        },
    )

    exit_code = run_cli(["https://example.gov.in/"])
    output = capsys.readouterr()

    assert exit_code == 1
    assert '"status": "failed"' in output.out
    assert "Target did not return auditable evidence." in output.out


def test_run_cli_returns_stable_error_when_pipeline_raises(monkeypatch, capsys) -> None:
    def raise_error(*args, **kwargs):
        raise RuntimeError("Unexpected pipeline error.")

    monkeypatch.setattr("scripts.run_complete_audit.run_complete_audit", raise_error)

    exit_code = run_cli(["https://example.gov.in/"])
    output = capsys.readouterr()

    assert exit_code == 1
    assert '"status": "error"' in output.out
    assert "Unexpected pipeline error." in output.out
