from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Any, Callable

from app.core.enums import AuditMode
from app.pipeline.complete_audit import run_complete_audit
from app.storage.artifacts import AuditArtifactStore
from app.storage.audit_store import AuditStore, StoredAuditRun


AuditRunner = Callable[..., dict]


@dataclass(frozen=True)
class AuditJob:
    audit_id: str
    requested_url: str
    audit_mode: str

    def to_dict(self) -> dict:
        return {
            "audit_id": self.audit_id,
            "requested_url": self.requested_url,
            "audit_mode": self.audit_mode,
        }


class AuditJobManager:
    """Local background audit job manager.

    This is the development bridge between the current Streamlit prototype and a
    future production worker queue. State is persisted in AuditStore so progress
    survives UI reruns; the in-memory Future map only controls this process.
    """

    def __init__(
        self,
        audit_store: AuditStore | None = None,
        artifact_store: AuditArtifactStore | None = None,
        runner: AuditRunner = run_complete_audit,
        max_workers: int = 2,
        max_pending_jobs: int = 10,
        max_runtime_seconds: float = 2700.0,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be at least 1.")
        if max_pending_jobs < max_workers:
            raise ValueError("max_pending_jobs must be greater than or equal to max_workers.")
        if max_runtime_seconds <= 0:
            raise ValueError("max_runtime_seconds must be greater than zero.")
        self.audit_store = audit_store or AuditStore()
        self.artifact_store = artifact_store or AuditArtifactStore()
        self.runner = runner
        self.max_pending_jobs = max_pending_jobs
        self.max_runtime_seconds = max_runtime_seconds
        self.executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="gigw-audit")
        self._futures: dict[str, Future] = {}
        self._lock = Lock()
        # This local manager cannot resume a thread that belonged to a previous
        # Streamlit process. Any persisted active state present at construction
        # is therefore orphaned; queued work can be safely reclaimed below.
        self.audit_store.expire_stale_active_runs(running_stale_seconds=0)
        self._recover_queued_runs()

    def submit(self, url: str, audit_mode: AuditMode = AuditMode.READINESS) -> AuditJob:
        with self._lock:
            self._prune_finished_futures_locked()
            if len(self._futures) >= self.max_pending_jobs:
                raise RuntimeError(
                    f"Audit queue is full ({self.max_pending_jobs} pending/running jobs). "
                    "Wait for a run to finish or cancel an existing run."
                )
            audit_id = self.audit_store.create_queued_run(url, audit_mode.value)
            if not self._schedule_queued_run_locked(audit_id, url, audit_mode):
                raise RuntimeError("Audit was queued but could not be claimed by the local worker.")
        return AuditJob(audit_id=audit_id, requested_url=url, audit_mode=audit_mode.value)

    def _recover_queued_runs(self) -> None:
        with self._lock:
            queued_runs = self.audit_store.list_runs_by_status({"queued"}, limit=500)
            for run in queued_runs:
                if len(self._futures) >= self.max_pending_jobs:
                    break
                self._schedule_queued_run_locked(
                    run.audit_id,
                    run.requested_url,
                    AuditMode(run.audit_mode),
                )

    def _schedule_queued_run_locked(
        self,
        audit_id: str,
        url: str,
        audit_mode: AuditMode,
    ) -> bool:
        if not self.audit_store.claim_queued_run(audit_id):
            return False
        future = self.executor.submit(self._run, audit_id, url, audit_mode)
        self._futures[audit_id] = future
        return True

    def _prune_finished_futures(self) -> None:
        with self._lock:
            self._prune_finished_futures_locked()

    def _prune_finished_futures_locked(self) -> None:
        finished_ids = [
            audit_id
            for audit_id, future in self._futures.items()
            if future.done()
        ]
        for audit_id in finished_ids:
            self._futures.pop(audit_id, None)

    def active_job_count(self) -> int:
        with self._lock:
            return sum(1 for future in self._futures.values() if not future.done())

    def _run(self, audit_id: str, url: str, audit_mode: AuditMode) -> None:
        run = self.audit_store.get_run(audit_id)
        if run and run.status == "cancel_requested":
            self.audit_store.finish_run(audit_id, status="cancelled", error="Audit was cancelled before start.")
            return
        if not run or run.status != "starting":
            return
        self.audit_store.mark_running(audit_id)
        deadline = monotonic() + self.max_runtime_seconds
        try:
            result = self.runner(
                url,
                audit_mode=audit_mode,
                persist=True,
                audit_store=self.audit_store,
                artifact_store=self.artifact_store,
                audit_id=audit_id,
                should_cancel=lambda: self._should_cancel(audit_id, deadline),
            )
            self._finish_if_runner_left_active(audit_id, url, result)
        except Exception as error:  # noqa: BLE001 - background jobs must persist failures.
            self.audit_store.finish_run(audit_id, status="error", error=str(error))

    def _finish_if_runner_left_active(
        self,
        audit_id: str,
        url: str,
        result: Any,
    ) -> None:
        run = self.audit_store.get_run(audit_id)
        if not run or run.status not in {"starting", "running", "cancel_requested"}:
            return
        if run.status == "cancel_requested":
            self.audit_store.finish_run(
                audit_id,
                status="cancelled",
                final_url=url,
                error="Audit cancellation was requested before the runner stored a final result.",
            )
            return

        if isinstance(result, dict):
            result_status = str(result.get("status") or "").lower()
            if result_status in {"completed", "failed", "error", "cancelled"}:
                terminal_status = "error" if result_status == "failed" else result_status
                reports = result.get("reports") if isinstance(result.get("reports"), dict) else {}
                self.audit_store.finish_run(
                    audit_id,
                    status=terminal_status,
                    final_url=result.get("final_url") or result.get("url") or url,
                    error=result.get("error"),
                    score=result.get("score"),
                    crawl=result.get("crawl"),
                    json_report=result.get("json_report") or reports.get("json"),
                    html_report=result.get("html_report") or reports.get("html"),
                    report_files=result.get("report_files"),
                    store_reports_inline=not bool(result.get("report_files")),
                )
                return

        self.audit_store.finish_run(
            audit_id,
            status="error",
            final_url=url,
            error=(
                "Audit runner returned without storing a final report. "
                "The job was closed to avoid leaving the dashboard stuck in a running state."
            ),
        )

    def _is_cancel_requested(self, audit_id: str) -> bool:
        run = self.audit_store.get_run(audit_id)
        return bool(run and run.status == "cancel_requested")

    def _should_cancel(self, audit_id: str, deadline: float) -> bool:
        if self._is_cancel_requested(audit_id):
            return True
        if monotonic() < deadline:
            return False
        self.audit_store.mark_cancel_requested(audit_id)
        self.audit_store.record_event(
            audit_id,
            "timeout_cancel_requested",
            "Audit exceeded the configured maximum runtime and was asked to stop.",
            {"max_runtime_seconds": self.max_runtime_seconds},
        )
        return True

    def cancel(self, audit_id: str) -> bool:
        run = self.audit_store.get_run(audit_id)
        if not run or run.status not in {"queued", "starting", "running", "cancel_requested"}:
            return False
        self.audit_store.mark_cancel_requested(audit_id)
        with self._lock:
            future = self._futures.get(audit_id)
        if future and future.cancel():
            self.audit_store.finish_run(audit_id, status="cancelled", error="Audit was cancelled before start.")
        return True

    def get_run(self, audit_id: str) -> StoredAuditRun | None:
        return self.audit_store.get_run(audit_id)

    def list_runs(self, limit: int = 20) -> list[StoredAuditRun]:
        return self.audit_store.list_runs(limit=limit)

    def list_events(self, audit_id: str) -> list[dict]:
        return self.audit_store.list_events(audit_id)

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=True)
