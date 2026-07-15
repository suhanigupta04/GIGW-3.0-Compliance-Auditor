from app.documents.evidence_plan import build_document_evidence_plan


def test_document_evidence_plan_marks_inventory_without_parsing() -> None:
    plan = build_document_evidence_plan(
        {
            "document_inventory": [
                {
                    "document_id": "doc_123",
                    "url": "https://example.gov.in/docs/report.pdf",
                    "source_page_url": "https://example.gov.in/",
                    "extension": "pdf",
                    "document_type": "pdf",
                    "link_text": "Annual Report",
                },
                {
                    "document_id": "doc_456",
                    "url": "https://example.gov.in/forms/service.docx",
                    "source_page_url": "https://example.gov.in/services",
                    "extension": "docx",
                    "document_type": "word",
                    "link_text": "Service Form",
                },
            ]
        }
    )

    assert plan["schema_version"] == "1.0"
    assert plan["status"] == "inventory_only"
    assert plan["summary"]["document_count"] == 2
    assert plan["summary"]["content_extracted_count"] == 0
    assert plan["summary"]["requires_fetch_count"] == 2
    assert plan["summary"]["document_type_counts"]["pdf"] == 1
    assert plan["summary"]["extension_counts"]["docx"] == 1
    assert plan["documents"][0]["planned_method"] == "pdf_text_metadata_extraction"
    assert plan["documents"][0]["content_extracted"] is False
    assert "not yet been fetched or parsed" in plan["documents"][0]["evidence_note"]


def test_document_evidence_plan_handles_empty_inventory() -> None:
    plan = build_document_evidence_plan({})

    assert plan["status"] == "not_applicable"
    assert plan["documents"] == []
    assert plan["summary"]["document_count"] == 0
