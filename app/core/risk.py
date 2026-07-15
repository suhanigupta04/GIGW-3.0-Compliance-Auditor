from __future__ import annotations

from typing import Any


_IMPORTANCE_LABELS = {
    "critical": "High official importance",
    "major": "Medium official importance",
    "minor": "Low official importance",
    "info": "Informational",
}


def official_importance_label(severity: str | None) -> str:
    severity_key = str(severity or "unknown").lower()
    return _IMPORTANCE_LABELS.get(severity_key, severity_key.replace("_", " ").title())


def derive_observed_risk(status: str | None, severity: str | None) -> dict[str, Any]:
    """Return evidence-based risk labels separate from official clause importance."""
    status_key = str(status or "unknown").lower()
    severity_key = str(severity or "unknown").lower()

    if status_key == "fail":
        if severity_key == "critical":
            return {
                "observed_risk_level": "critical_observed_failure",
                "observed_risk_label": "Observed critical failure",
                "is_observed_failure": True,
            }
        if severity_key == "major":
            return {
                "observed_risk_level": "major_observed_failure",
                "observed_risk_label": "Observed major failure",
                "is_observed_failure": True,
            }
        return {
            "observed_risk_level": "minor_observed_failure",
            "observed_risk_label": "Observed minor failure",
            "is_observed_failure": True,
        }

    if status_key == "partial":
        return {
            "observed_risk_level": "incomplete_evidence",
            "observed_risk_label": "Incomplete evidence",
            "is_observed_failure": False,
        }

    if status_key == "manual":
        return {
            "observed_risk_level": "manual_review_pending",
            "observed_risk_label": "Manual review pending",
            "is_observed_failure": False,
        }

    if status_key == "pass":
        return {
            "observed_risk_level": "no_observed_issue",
            "observed_risk_label": "No observed issue",
            "is_observed_failure": False,
        }

    if status_key in {"not_applicable", "not_checked"}:
        return {
            "observed_risk_level": status_key,
            "observed_risk_label": status_key.replace("_", " ").title(),
            "is_observed_failure": False,
        }

    if status_key == "error":
        return {
            "observed_risk_level": "audit_error",
            "observed_risk_label": "Audit error",
            "is_observed_failure": False,
        }

    return {
        "observed_risk_level": "unknown",
        "observed_risk_label": "Unknown",
        "is_observed_failure": False,
    }


def enrich_finding_risk(finding: dict[str, Any]) -> dict[str, Any]:
    enriched = dict(finding)
    severity = enriched.get("severity")
    enriched["official_importance"] = str(severity or "unknown")
    enriched["official_importance_label"] = official_importance_label(
        str(severity or "unknown")
    )
    enriched.update(derive_observed_risk(enriched.get("status"), severity))
    return enriched
