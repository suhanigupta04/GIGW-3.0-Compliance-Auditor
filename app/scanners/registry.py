from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.core.enums import Domain
from app.scanners.base import Finding
from app.scanners.gigw_scanner import (
    run_accessibility_checks,
    run_cybersecurity_checks,
    run_lifecycle_checks,
    run_quality_checks,
)


ScannerFunction = Callable[[dict], list[Finding]]


@dataclass(frozen=True)
class ScannerRegistration:
    scanner_id: str
    domain: Domain
    run: ScannerFunction
    description: str


SCANNER_REGISTRY: tuple[ScannerRegistration, ...] = (
    ScannerRegistration(
        scanner_id="quality.seed_rules",
        domain=Domain.QUALITY,
        run=run_quality_checks,
        description="Seed quality checks migrated from the day-one prototype.",
    ),
    ScannerRegistration(
        scanner_id="accessibility.seed_rules",
        domain=Domain.ACCESSIBILITY,
        run=run_accessibility_checks,
        description="Seed accessibility checks before axe/Pa11y integration.",
    ),
    ScannerRegistration(
        scanner_id="cybersecurity.seed_rules",
        domain=Domain.CYBERSECURITY,
        run=run_cybersecurity_checks,
        description="Seed passive cybersecurity checks before header/TLS expansion.",
    ),
    ScannerRegistration(
        scanner_id="lifecycle.seed_rules",
        domain=Domain.LIFECYCLE,
        run=run_lifecycle_checks,
        description="Seed lifecycle checks before multi-page crawl expansion.",
    ),
)


def run_registered_scanners(page: dict) -> list[Finding]:
    findings: list[Finding] = []
    for registration in SCANNER_REGISTRY:
        findings.extend(registration.run(page))
    return findings
