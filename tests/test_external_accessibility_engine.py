from app.accessibility.external_engine import (
    AxeEngineConfig,
    normalize_axe_results,
    run_axe_on_page,
    summarize_external_accessibility_analyses,
)


def test_normalize_axe_results_maps_wcag_tags_to_official_gigw_clauses() -> None:
    raw = {
        "url": "https://example.gov.in/",
        "testEngine": {"name": "axe-core", "version": "4.10.0"},
        "violations": [
            {
                "id": "image-alt",
                "impact": "critical",
                "help": "Images must have alternate text",
                "description": "Ensures <img> elements have alternate text or a role of none/presentation",
                "helpUrl": "https://dequeuniversity.com/rules/axe/4.10/image-alt",
                "tags": ["cat.text-alternatives", "wcag111"],
                "nodes": [
                    {
                        "target": ["img.logo"],
                        "html": '<img class="logo" src="/logo.png">',
                        "failureSummary": "Fix any of the following: Element does not have an alt attribute",
                    }
                ],
            }
        ],
        "passes": [
            {
                "id": "html-has-lang",
                "impact": "serious",
                "help": "The html element must have a lang attribute",
                "tags": ["wcag311"],
                "nodes": [{"target": ["html"], "html": '<html lang="en">'}],
            }
        ],
        "incomplete": [],
    }

    analysis = normalize_axe_results(raw, "https://example.gov.in/")

    assert analysis["status"] == "fail"
    assert analysis["engine"] == "axe-core"
    assert analysis["engine_version"] == "4.10.0"
    assert analysis["summary"]["violation_count"] == 1
    assert analysis["summary"]["pass_count"] == 1
    assert "A01" in analysis["rules"][0]["related_gigw_clauses"]
    assert "A38" in analysis["rules"][1]["related_gigw_clauses"]
    assert analysis["rules"][0]["nodes"][0]["target"] == ["img.logo"]
    assert "A01" in analysis["summary"]["related_clause_ids"]
    assert "WCAG tags" in analysis["summary"]["mapping_basis"]


def test_external_accessibility_summary_keeps_empty_engine_not_configured() -> None:
    summary = summarize_external_accessibility_analyses([])

    assert summary["status"] == "not_configured"
    assert summary["page_count"] == 0
    assert "No external accessibility engine" in summary["engine_note"]


def test_external_accessibility_summary_aggregates_pages() -> None:
    first = normalize_axe_results(
        {
            "violations": [
                {
                    "id": "image-alt",
                    "tags": ["wcag111"],
                    "nodes": [{"target": ["img.one"]}, {"target": ["img.two"]}],
                }
            ],
            "passes": [],
            "incomplete": [{"id": "color-contrast", "tags": ["wcag143"], "nodes": []}],
        },
        "https://example.gov.in/",
    )
    second = normalize_axe_results(
        {
            "violations": [],
            "passes": [{"id": "html-has-lang", "tags": ["wcag311"], "nodes": []}],
            "incomplete": [],
        },
        "https://example.gov.in/contact",
    )

    summary = summarize_external_accessibility_analyses([first, second])

    assert summary["status"] == "fail"
    assert summary["page_count"] == 2
    assert summary["violation_count"] == 1
    assert summary["violation_node_count"] == 2
    assert summary["violation_page_count"] == 1
    assert summary["incomplete_count"] == 1
    assert summary["incomplete_page_count"] == 1
    assert summary["pass_count"] == 1
    assert {"A01", "A14", "A38"}.issubset(set(summary["related_clause_ids"]))
    assert "official GIGW accessibility clause" in summary["mapping_basis"]


class _FakeAxePage:
    def __init__(self) -> None:
        self.injected_path = None

    def add_script_tag(self, path: str) -> None:
        self.injected_path = path

    def evaluate(self, _script: str, _tags: list[str]) -> dict:
        return {
            "url": "https://example.gov.in/",
            "violations": [{"id": "image-alt", "tags": ["wcag111"], "nodes": []}],
            "passes": [],
            "incomplete": [],
        }


def test_run_axe_on_page_uses_local_source_and_normalizes_results(tmp_path) -> None:
    axe_source = tmp_path / "axe.min.js"
    axe_source.write_text("globalThis.axe = { run: async () => ({ violations: [] }) };", encoding="utf-8")
    page = _FakeAxePage()

    analysis = run_axe_on_page(
        page,
        "https://example.gov.in/",
        AxeEngineConfig(source_path=axe_source),
    )

    assert page.injected_path == str(axe_source)
    assert analysis["status"] == "fail"
    assert analysis["summary"]["violation_count"] == 1
    assert analysis["rules"][0]["related_gigw_clauses"] == ["A01"]


def test_run_axe_on_page_reports_unavailable_when_source_is_missing(tmp_path) -> None:
    analysis = run_axe_on_page(
        _FakeAxePage(),
        "https://example.gov.in/",
        AxeEngineConfig(source_path=tmp_path / "missing-axe.min.js"),
    )

    assert analysis["status"] == "unavailable"
    assert "not found" in analysis["summary"]["engine_note"]
