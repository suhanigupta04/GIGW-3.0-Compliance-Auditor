from copy import deepcopy

from app.evidence.graph import build_evidence_graph
from app.evidence.validator import validate_evidence_graph


def _valid_graph() -> dict:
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
                    "signals": {"title": "Example Portal"},
                }
            ],
        },
        [
            {
                "clause_id": "Q05",
                "status": "pass",
                "evidence": "Last updated information found.",
                "confidence": 0.9,
                "method": "rule",
                "automation_level": "automated",
                "evidence_locations": [
                    {
                        "page_url": "https://example.gov.in/",
                        "signal": "title",
                    }
                ],
            }
        ],
        audit_url="https://example.gov.in/",
    )


def test_validate_evidence_graph_accepts_builder_output() -> None:
    result = validate_evidence_graph(_valid_graph())

    assert result.valid is True
    assert result.errors == []
    assert result.evidence_item_count > 0
    assert result.page_count == 1
    assert result.clause_link_count == 1


def test_validate_evidence_graph_rejects_unknown_page_evidence_id() -> None:
    graph = deepcopy(_valid_graph())
    graph["pages"][0]["evidence_ids"].append("ev_missing")

    result = validate_evidence_graph(graph)

    assert result.valid is False
    assert any("references unknown evidence IDs" in error for error in result.errors)


def test_validate_evidence_graph_rejects_duplicate_evidence_id() -> None:
    graph = deepcopy(_valid_graph())
    graph["evidence_items"][1]["evidence_id"] = graph["evidence_items"][0]["evidence_id"]

    result = validate_evidence_graph(graph)

    assert result.valid is False
    assert any("Duplicate evidence_id" in error for error in result.errors)


def test_validate_evidence_graph_rejects_bad_confidence_and_summary_count() -> None:
    graph = deepcopy(_valid_graph())
    graph["evidence_items"][0]["confidence"] = 1.5
    graph["summary"]["evidence_item_count"] = 999

    result = validate_evidence_graph(graph)

    assert result.valid is False
    assert any("confidence must be between 0 and 1" in error for error in result.errors)
    assert any("summary.evidence_item_count" in error for error in result.errors)
