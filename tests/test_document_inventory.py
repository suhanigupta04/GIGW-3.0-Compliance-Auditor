from app.crawler.document_inventory import (
    build_document_record,
    build_document_records_from_links,
    build_rendered_document_inventory,
    group_duplicate_documents,
)


def test_build_document_record_normalizes_metadata() -> None:
    record = build_document_record(
        "https://example.gov.in/publications",
        {
            "href": "/docs/report.pdf?download=1",
            "text": " Annual   Report ",
            "title": "PDF report",
            "aria_label": "Download annual report",
            "target": "_blank",
            "rel": ["noopener"],
            "context": "Annual Report PDF 2 MB Download and view with PDF reader",
            "size_text": "2 MB",
            "format_hint": "PDF",
            "usage_instruction_present": True,
        },
        "https://example.gov.in/docs/report.pdf?download=1",
    ).to_dict()

    assert record["document_id"].startswith("doc_")
    assert record["extension"] == "pdf"
    assert record["document_type"] == "pdf"
    assert record["link_text"] == "Annual Report"
    assert record["source_page_url"] == "https://example.gov.in/publications"
    assert record["context"] == "Annual Report PDF 2 MB Download and view with PDF reader"
    assert record["size_text"] == "2 MB"
    assert record["format_hint"] == "PDF"
    assert record["usage_instruction_present"] is True


def test_group_duplicate_documents_by_stable_document_id() -> None:
    first = build_document_record(
        "https://example.gov.in/publications",
        {"href": "/docs/report.pdf", "text": "Annual Report"},
        "https://example.gov.in/docs/report.pdf",
    ).to_dict()
    second = build_document_record(
        "https://example.gov.in/downloads",
        {"href": "/docs/report.pdf", "text": "Report PDF"},
        "https://example.gov.in/docs/report.pdf",
    ).to_dict()

    groups = group_duplicate_documents([first, second])

    assert len(groups) == 1
    assert groups[0]["count"] == 2
    assert groups[0]["source_pages"] == [
        "https://example.gov.in/downloads",
        "https://example.gov.in/publications",
    ]


def test_build_document_records_detects_document_links_without_file_extension() -> None:
    records = build_document_records_from_links(
        "https://example.gov.in/publications",
        [
            {
                "href": "/writereaddata/download?id=123",
                "text": "Annual Report PDF",
                "context": "Download Annual Report PDF 2 MB",
            },
            {
                "href": "/contact",
                "text": "Contact us",
            },
        ],
    )

    assert len(records) == 1
    assert records[0].url == "https://example.gov.in/writereaddata/download?id=123"
    assert records[0].extension == "pdf"
    assert records[0].document_type == "pdf"


def test_document_inventory_does_not_treat_document_category_pages_as_files() -> None:
    records = build_document_records_from_links(
        "https://example.gov.in/my-government/documents",
        [
            {
                "href": "/my-government/documents?type=Annual Report",
                "text": "Annual Report",
            },
            {
                "href": "/documents/download?id=123",
                "text": "Annual Report PDF",
            },
        ],
    )

    assert len(records) == 1
    assert records[0].url == "https://example.gov.in/documents/download?id=123"


def test_build_rendered_document_inventory_uses_rendered_dom_links() -> None:
    inventory = build_rendered_document_inventory(
        [
            {
                "status": "completed",
                "final_url": "https://example.gov.in/",
                "links": [
                    {
                        "href": "https://example.gov.in/sites/default/files/circular",
                        "text": "Circular DOCX",
                    }
                ],
            }
        ]
    )

    assert len(inventory) == 1
    assert inventory[0]["extension"] == "docx"
    assert inventory[0]["source_layer"] == "rendered_dom"
