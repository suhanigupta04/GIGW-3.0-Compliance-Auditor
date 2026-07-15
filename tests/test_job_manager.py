from threading import Event
from time import sleep

from app.core.enums import AuditMode
from app.pipeline.job_manager import AuditJobManager
from app.storage.artifacts import AuditArtifactStore
from app.storage.audit_store import AuditStore


def test_job_manager_runs_complete_audit_with_persisted_status(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    artifacts = AuditArtifactStore(tmp_path / "artifacts")
    captured = {}

    def fake_runner(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        kwargs["audit_store"].finish_run(
            kwargs["audit_id"],
            status="completed",
            final_url=url,
            score={"compliance_score": 100},
        )
        return {"status": "completed"}

    manager = AuditJobManager(store, artifacts, runner=fake_runner, max_workers=1)
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
        events = manager.list_events(job.audit_id)
    finally:
        manager.shutdown()

    assert run is not None
    assert run.status == "completed"
    assert run.final_url == "https://example.gov.in/"
    assert captured["audit_id"] == job.audit_id
    assert captured["persist"] is True
    assert "queued" in [event["event_type"] for event in events]
    assert "running" in [event["event_type"] for event in events]
    assert "finished" in [event["event_type"] for event in events]


def test_job_manager_persists_runner_errors(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    def broken_runner(_url, **_kwargs):
        raise RuntimeError("boom")

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=broken_runner,
        max_workers=1,
    )
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
    finally:
        manager.shutdown()

    assert run is not None
    assert run.status == "error"
    assert run.error == "boom"


def test_job_manager_closes_runner_that_returns_without_finishing(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    def incomplete_runner(_url, **_kwargs):
        return {"status": "running"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=incomplete_runner,
        max_workers=1,
    )
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
    finally:
        manager.shutdown()

    assert run is not None
    assert run.status == "error"
    assert "without storing a final report" in run.error


def test_job_manager_persists_returned_terminal_result_if_runner_does_not_finish(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    def returning_runner(url, **_kwargs):
        return {
            "status": "completed",
            "url": url,
            "score": {"tested_compliance_score": 100},
            "crawl": {"status": "completed", "completed_pages": 1},
            "report_files": {"json_report": str(tmp_path / "report.json")},
        }

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=returning_runner,
        max_workers=1,
    )
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
    finally:
        manager.shutdown()

    assert run is not None
    assert run.status == "completed"
    assert run.final_url == "https://example.gov.in/"
    assert run.score == {"tested_compliance_score": 100}
    assert run.crawl == {"status": "completed", "completed_pages": 1}
    assert run.report_files == {"json_report": str(tmp_path / "report.json")}


def test_job_manager_stores_nested_reports_from_returned_terminal_result(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    def returning_runner(url, **_kwargs):
        return {
            "status": "completed",
            "url": url,
            "score": {"tested_compliance_score": 75},
            "crawl": {"status": "completed", "completed_pages": 2},
            "reports": {
                "json": {"audit": {"url": url}, "findings": []},
                "html": "<html><body>report</body></html>",
            },
        }

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=returning_runner,
        max_workers=1,
    )
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
    finally:
        manager.shutdown()

    assert run is not None
    assert run.status == "completed"
    assert run.json_report == {"audit": {"url": "https://example.gov.in/"}, "findings": []}
    assert run.html_report == "<html><body>report</body></html>"


def test_job_manager_can_cancel_queued_job(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    started = Event()
    release = Event()

    def blocking_runner(_url, **kwargs):
        started.set()
        release.wait(timeout=5)
        kwargs["audit_store"].finish_run(kwargs["audit_id"], status="completed")
        return {"status": "completed"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=blocking_runner,
        max_workers=1,
    )
    try:
        first = manager.submit("https://first.gov.in/", AuditMode.READINESS)
        assert started.wait(timeout=5)
        second = manager.submit("https://second.gov.in/", AuditMode.READINESS)

        cancelled = manager.cancel(second.audit_id)
        release.set()
        manager._futures[first.audit_id].result(timeout=5)

        second_run = manager.get_run(second.audit_id)
    finally:
        release.set()
        manager.shutdown()

    assert cancelled is True
    assert second_run is not None
    assert second_run.status == "cancelled"


def test_job_manager_marks_running_job_for_cooperative_cancellation(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    started = Event()
    release = Event()

    def cancellable_runner(_url, **kwargs):
        started.set()
        release.wait(timeout=5)
        if kwargs["should_cancel"]():
            kwargs["audit_store"].finish_run(
                kwargs["audit_id"],
                status="cancelled",
                error="Audit cancellation was requested.",
            )
        else:
            kwargs["audit_store"].finish_run(kwargs["audit_id"], status="completed")
        return {"status": "cancelled"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=cancellable_runner,
        max_workers=1,
    )
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        assert started.wait(timeout=5)

        cancelled = manager.cancel(job.audit_id)
        release.set()
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
    finally:
        release.set()
        manager.shutdown()

    assert cancelled is True
    assert run is not None
    assert run.status == "cancelled"


def test_job_manager_prunes_finished_futures_before_new_submission(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    def fake_runner(url, **kwargs):
        kwargs["audit_store"].finish_run(kwargs["audit_id"], status="completed", final_url=url)
        return {"status": "completed"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=fake_runner,
        max_workers=1,
    )
    try:
        first = manager.submit("https://first.gov.in/", AuditMode.READINESS)
        manager._futures[first.audit_id].result(timeout=5)
        second = manager.submit("https://second.gov.in/", AuditMode.READINESS)
        assert first.audit_id not in manager._futures
        manager._futures[second.audit_id].result(timeout=5)
    finally:
        manager.shutdown()


def test_job_manager_rejects_submissions_when_pending_queue_is_full(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    started = Event()
    release = Event()

    def blocking_runner(_url, **kwargs):
        started.set()
        release.wait(timeout=5)
        kwargs["audit_store"].finish_run(kwargs["audit_id"], status="completed")
        return {"status": "completed"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=blocking_runner,
        max_workers=1,
        max_pending_jobs=1,
    )
    try:
        manager.submit("https://first.gov.in/", AuditMode.READINESS)
        assert started.wait(timeout=5)
        try:
            manager.submit("https://second.gov.in/", AuditMode.READINESS)
        except RuntimeError as error:
            assert "Audit queue is full" in str(error)
        else:
            raise AssertionError("Expected a full audit queue to reject the submission.")
    finally:
        release.set()
        manager.shutdown()


def test_job_manager_creates_separate_runs_for_duplicate_url_submission(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    started = Event()
    release = Event()

    def blocking_runner(_url, **kwargs):
        started.set()
        release.wait(timeout=5)
        kwargs["audit_store"].finish_run(kwargs["audit_id"], status="completed")
        return {"status": "completed"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=blocking_runner,
        max_workers=1,
    )
    try:
        first = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        assert started.wait(timeout=5)
        duplicate = manager.submit("https://example.gov.in/", AuditMode.READINESS)
    finally:
        release.set()
        manager.shutdown()

    assert duplicate.audit_id != first.audit_id
    assert len(store.list_runs(limit=10)) == 2


def test_job_manager_recovers_all_queued_jobs_without_deduplicating_by_url(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    artifacts = AuditArtifactStore(tmp_path / "artifacts")
    older_id = store.create_queued_run("https://example.gov.in/", AuditMode.READINESS.value)
    newer_id = store.create_queued_run("https://example.gov.in/", AuditMode.READINESS.value)

    def fake_runner(url, **kwargs):
        kwargs["audit_store"].finish_run(kwargs["audit_id"], status="completed", final_url=url)
        return {"status": "completed"}

    manager = AuditJobManager(store, artifacts, runner=fake_runner, max_workers=1)
    try:
        manager._futures[older_id].result(timeout=5)
        manager._futures[newer_id].result(timeout=5)
    finally:
        manager.shutdown()

    assert store.get_run(older_id).status == "completed"
    assert store.get_run(newer_id).status == "completed"


def test_job_manager_requests_cancellation_after_runtime_budget(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")

    def slow_runner(_url, **kwargs):
        while not kwargs["should_cancel"]():
            sleep(0.01)
        kwargs["audit_store"].finish_run(
            kwargs["audit_id"],
            status="cancelled",
            error="Audit exceeded configured runtime.",
        )
        return {"status": "cancelled"}

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=slow_runner,
        max_workers=1,
        max_runtime_seconds=0.01,
    )
    try:
        job = manager.submit("https://example.gov.in/", AuditMode.READINESS)
        manager._futures[job.audit_id].result(timeout=5)
        run = manager.get_run(job.audit_id)
        events = manager.list_events(job.audit_id)
    finally:
        manager.shutdown()

    assert run is not None
    assert run.status == "cancelled"
    assert any(event["event_type"] == "timeout_cancel_requested" for event in events)


def test_job_manager_expires_running_job_left_by_previous_process(tmp_path) -> None:
    store = AuditStore(tmp_path / "audits.sqlite3")
    orphaned_id = store.create_run("https://orphaned.gov.in/", AuditMode.READINESS.value)

    manager = AuditJobManager(
        store,
        AuditArtifactStore(tmp_path / "artifacts"),
        runner=lambda *_args, **_kwargs: {"status": "completed"},
        max_workers=1,
    )
    try:
        orphaned = store.get_run(orphaned_id)
    finally:
        manager.shutdown()

    assert orphaned.status == "error"
    assert "stopped reporting progress" in orphaned.error
