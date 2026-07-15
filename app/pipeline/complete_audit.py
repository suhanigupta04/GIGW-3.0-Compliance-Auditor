from __future__ import annotations

from pathlib import Path
from typing import Callable

from app.ai.adapters import AIAdapter
from app.ai.factory import build_ai_adapter_from_settings
from app.core.audit_profile import get_audit_profile
from app.core.enums import AuditMode
from app.crawler.soft_404 import Soft404Config
from app.pipeline.orchestrator import run_audit_for_url
from app.security.tls import PassiveSecurityConfig
from app.storage.artifacts import AuditArtifactStore
from app.storage.audit_store import AuditStore


def run_complete_audit(
    url: str,
    audit_mode: AuditMode = AuditMode.READINESS,
    output_dir: str | Path | None = None,
    persist: bool = True,
    audit_store: AuditStore | None = None,
    artifact_store: AuditArtifactStore | None = None,
    audit_id: str | None = None,
    should_cancel: Callable[[], bool] | None = None,
    ai_adapter: AIAdapter | None = None,
) -> dict:
    """Run the single complete GIGW audit evidence pipeline.

    The UI should not manually assemble crawl/render/document/security configs.
    Keeping that wiring here makes the foundation easier to test and prevents
    Streamlit hot-reload drift from breaking individual keyword arguments.
    """

    audit_profile = get_audit_profile()
    return run_audit_for_url(
        url,
        audit_mode=audit_mode,
        output_dir=output_dir,
        crawl_config=audit_profile.crawl_config(audit_mode),
        render_config=audit_profile.render_config(audit_mode),
        document_fetch_config=audit_profile.document_fetch_config(audit_mode),
        security_config=PassiveSecurityConfig(
            audit_mode=audit_mode,
            timeout_seconds=float(getattr(audit_profile, "tls_timeout_seconds", 10.0)),
        ),
        soft_404_config=Soft404Config(audit_mode=audit_mode),
        audit_profile=audit_profile.to_dict(),
        persist=persist,
        audit_store=audit_store,
        artifact_store=artifact_store,
        audit_id=audit_id,
        should_cancel=should_cancel,
        ai_adapter=ai_adapter or build_ai_adapter_from_settings(),
    )
