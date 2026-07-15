from app.storage.audit_store import AuditStore


def test_audit_store_persists_completed_run(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in", "readiness")

    store.record_event(audit_id, "crawl_started", "Crawler started.")
    store.finish_run(
        audit_id,
        status="completed",
        final_url="https://example.gov.in/",
        score={"compliance_score": 82},
        crawl={"status": "completed", "pages": [{"final_url": "https://example.gov.in/"}]},
        json_report={"audit": {"audit_id": audit_id}},
        html_report="<html></html>",
        report_files={"json_path": "report.json"},
    )

    stored = store.get_run(audit_id)
    events = store.list_events(audit_id)

    assert stored is not None
    assert stored.status == "completed"
    assert stored.final_url == "https://example.gov.in/"
    assert stored.score["compliance_score"] == 82
    assert stored.crawl["pages"][0]["final_url"] == "https://example.gov.in/"
    assert stored.json_report["audit"]["audit_id"] == audit_id
    assert stored.html_report == "<html></html>"
    assert stored.report_files["json_path"] == "report.json"
    assert [event["event_type"] for event in events] == ["created", "crawl_started", "finished"]


def test_audit_store_lists_newest_runs_first(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    older_id = store.create_run("https://older.gov.in", "readiness")
    newer_id = store.create_run("https://newer.gov.in", "official_pre_audit")

    runs = store.list_runs(limit=2)

    assert [run.audit_id for run in runs] == [newer_id, older_id]


def test_audit_store_history_listing_does_not_hydrate_large_reports(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in", "readiness")
    store.finish_run(
        audit_id,
        status="completed",
        json_report={"large": "x" * 100_000},
        html_report="<html>large</html>",
    )

    listed = store.list_runs(limit=1)[0]
    selected = store.get_run(audit_id)

    assert listed.json_report is None
    assert listed.html_report is None
    assert selected.json_report["large"].startswith("x")
    assert selected.html_report == "<html>large</html>"


def test_audit_store_loads_reports_from_artifact_files_without_inline_blobs(tmp_path) -> None:
    json_path = tmp_path / "report.json"
    html_path = tmp_path / "report.html"
    json_path.write_text('{"audit": {"status": "completed"}}', encoding="utf-8")
    html_path.write_text("<html>artifact report</html>", encoding="utf-8")
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in", "readiness")

    store.finish_run(
        audit_id,
        status="completed",
        json_report={"should": "not be stored inline"},
        html_report="<html>should not be stored inline</html>",
        report_files={"json_report": str(json_path), "html_report": str(html_path)},
        store_reports_inline=False,
    )

    with store._connect() as connection:
        row = connection.execute(
            "SELECT json_report_json, html_report FROM audit_runs WHERE audit_id = ?",
            (audit_id,),
        ).fetchone()
    selected = store.get_run(audit_id)

    assert row["json_report_json"] is None
    assert row["html_report"] is None
    assert selected.json_report["audit"]["status"] == "completed"
    assert selected.html_report == "<html>artifact report</html>"


def test_audit_store_creates_query_indexes(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    with store._connect() as connection:
        indexes = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            ).fetchall()
        }

    assert "idx_audit_runs_status_created" in indexes
    assert "idx_audit_events_audit_id_event_id" in indexes


def test_audit_store_saves_recoverable_checkpoint_without_finishing_run(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in", "readiness")

    store.save_checkpoint(
        audit_id,
        crawl={"status": "partial", "pages": [{"final_url": "https://example.gov.in/"}]},
        final_url="https://example.gov.in/",
        status="running",
        stage="primary_crawl",
    )

    stored = store.get_run(audit_id)
    events = store.list_events(audit_id)

    assert stored is not None
    assert stored.status == "running"
    assert stored.completed_at is None
    assert stored.crawl["status"] == "partial"
    assert stored.final_url == "https://example.gov.in/"
    assert events[-1]["event_type"] == "checkpoint_saved"
    assert events[-1]["metadata"]["stage"] == "primary_crawl"


def test_audit_store_claims_queued_run_only_once(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_queued_run("https://example.gov.in", "readiness")

    assert store.claim_queued_run(audit_id) is True
    assert store.claim_queued_run(audit_id) is False
    assert store.get_run(audit_id).status == "starting"


def test_audit_store_expires_abandoned_running_job(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in", "readiness")
    with store._connect() as connection:
        connection.execute(
            "UPDATE audit_runs SET updated_at = ? WHERE audit_id = ?",
            ("2000-01-01T00:00:00+00:00", audit_id),
        )

    expired = store.expire_stale_active_runs(running_stale_seconds=1)

    run = store.get_run(audit_id)
    assert expired == [audit_id]
    assert run.status == "error"
    assert "stopped reporting progress" in run.error


def test_audit_store_compacts_large_event_metadata(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    audit_id = store.create_run("https://example.gov.in", "readiness")

    store.record_event(
        audit_id,
        "large_diagnostic",
        "Large diagnostic event.",
        {
            "broken_by_source": {
                f"https://example.gov.in/page-{index}": [
                    f"https://example.gov.in/broken-{item}"
                    for item in range(100)
                ]
                for index in range(100)
            },
            "raw_text": "x" * 50_000,
        },
    )

    event = store.list_events(audit_id)[-1]

    assert event["event_type"] == "large_diagnostic"
    assert event["metadata"]["_truncated"] is True
    assert event["metadata"]["original_json_chars"] > event["metadata"]["max_json_chars"]
