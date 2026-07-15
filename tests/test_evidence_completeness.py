from app.evidence.completeness import assess_evidence_completeness


def _graph(**evidence_type_counts) -> dict:
    return {
        "summary": {
            "evidence_type_counts": evidence_type_counts,
        }
    }


def test_evidence_completeness_covers_all_catalog_clauses() -> None:
    assessment = assess_evidence_completeness({}, _graph())

    assert assessment.valid is True
    assert assessment.summary["clause_count"] == 88
    assert len(assessment.clauses) == 88
    assert assessment.summary["not_judgeable_clause_count"] > 0


def test_public_crawl_channel_requires_a_completed_page() -> None:
    missing = assess_evidence_completeness(
        {"crawl": {"pages": [{"status": "timeout"}]}},
        _graph(),
    )
    collected = assess_evidence_completeness(
        {"crawl": {"pages": [{"status": "completed"}]}},
        _graph(),
    )

    assert missing.channel_status["public_crawl"]["collected"] is False
    assert collected.channel_status["public_crawl"]["collected"] is True


def test_public_crawl_channel_includes_completed_supplemental_acquisition() -> None:
    assessment = assess_evidence_completeness(
        {
            "crawl": {"pages": [{"status": "timeout"}]},
            "language_target_crawl": {"pages": [{"status": "completed"}]},
            "rendered_route_crawl": {"pages": [{"status": "completed"}]},
        },
        _graph(),
    )

    assert assessment.channel_status["public_crawl"]["collected"] is True
    assert assessment.channel_status["public_crawl"]["evidence_count"] == 2


def test_visual_model_output_remains_missing_until_real_model_layer_exists() -> None:
    assessment = assess_evidence_completeness(
        {
            "rendered_pages": [
                {
                    "status": "completed",
                    "screenshot_path": "page.png",
                }
            ]
        },
        _graph(),
    )

    assert assessment.channel_status["screenshot"]["collected"] is True
    assert assessment.channel_status["visual_model_output"]["collected"] is False


def test_visual_model_output_channel_uses_accepted_vlm_findings_only() -> None:
    assessment = assess_evidence_completeness(
        {
            "ai_execution": {
                "accepted_findings": [
                    {
                        "clause_id": "Q01",
                        "method": "vlm",
                        "metadata": {"ai_roles": ["vlm_judgement"]},
                    }
                ]
            }
        },
        _graph(),
    )

    assert assessment.channel_status["visual_model_output"]["collected"] is True
    assert assessment.channel_status["visual_model_output"]["evidence_count"] == 1


def test_rag_clause_context_channel_uses_retrieval_grounded_task_packets() -> None:
    assessment = assess_evidence_completeness(
        {
            "ai_task_plan": {
                "summary": {"retrieval_grounded_task_count": 2},
                "tasks": [],
            }
        },
        _graph(),
    )

    assert assessment.channel_status["rag_clause_context"]["collected"] is True
    assert assessment.channel_status["rag_clause_context"]["evidence_count"] == 2


def test_document_text_and_ocr_are_distinct_channels() -> None:
    assessment = assess_evidence_completeness(
        {
            "document_fetch": {
                "documents": [
                    {
                        "content_extracted": True,
                        "extraction_metadata": {
                            "text_layer": {"ocr_performed": False},
                        },
                    }
                ]
            }
        },
        _graph(),
    )

    assert assessment.channel_status["document_text"]["collected"] is True
    assert assessment.channel_status["ocr_text"]["collected"] is False


def test_ocr_channel_reports_runtime_readiness_without_marking_text_collected() -> None:
    assessment = assess_evidence_completeness(
        {
            "ocr_readiness": {
                "ready_for_ocr": False,
                "python_adapter_available": False,
                "native_runtime_available": False,
                "errors": ["pytesseract is not installed."],
            }
        },
        _graph(),
    )

    assert assessment.channel_status["ocr_text"]["collected"] is False
    assert assessment.channel_status["ocr_text"]["ready_for_collection"] is False
    assert assessment.channel_status["ocr_text"]["readiness_status"] == "blocked"
    assert assessment.channel_status["ocr_text"]["readiness_errors"] == [
        "pytesseract is not installed."
    ]
