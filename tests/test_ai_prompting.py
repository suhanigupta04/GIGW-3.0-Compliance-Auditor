from app.ai.prompting import build_model_request_payload


PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
    b"\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
    b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _task() -> dict:
    return {
        "task_id": "ai_task_q09",
        "clause_id": "Q09",
        "domain": "quality",
        "title": "About us",
        "official_statement": "Information about the department should be present.",
        "evaluator_action": "Check public evidence.",
        "reference": "GIGW 3.0 Quality Guideline 9",
        "guideline_version": "GIGW 3.0",
        "catalog_record_hash": "hash",
        "official_clause_context": {
            "statement": "Information about the department should be present.",
            "developer_action": "Add accurate about-us content.",
            "catalog_record_hash": "hash",
        },
        "automation_context": {
            "automation_strategy": "Use NLP over bounded public evidence.",
            "human_review_policy": "Review before final judgement.",
        },
        "primary_method": "nlp",
        "ai_roles": ["nlp_judgement"],
        "processing_layers": {
            "retrieval_grounding": {"layer": "rag", "enabled": True},
            "judgement": {"layer": "nlp", "enabled": True},
        },
        "judgement_rubric": {
            "rubric_id": "nlp_bounded_judgement_v1",
            "judgement_layer": "nlp",
        },
        "evidence_ids": ["ev_1"],
        "evidence_items": [
            {
                "evidence_id": "ev_1",
                "summary": "About page text was collected.",
                "value": "About the department.",
            }
        ],
        "visual_inputs": [],
        "execution_allowed": True,
        "final_judgement_allowed": False,
        "allowed_final_statuses": [],
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.7,
        "limitations": ["Bounded text evidence only."],
    }


def test_model_request_payload_is_evidence_bound_and_abstention_first() -> None:
    payload = build_model_request_payload(_task())

    assert payload["schema_version"] == "1.0"
    assert "return status='abstain'" in payload["system_instruction"]
    assert payload["task"]["clause_id"] == "Q09"
    assert payload["task"]["official_statement"] == "Information about the department should be present."
    assert payload["task"]["official_clause_context"]["developer_action"] == "Add accurate about-us content."
    assert payload["task"]["automation_context"]["automation_strategy"] == "Use NLP over bounded public evidence."
    assert payload["task"]["processing_layers"]["retrieval_grounding"]["layer"] == "rag"
    assert payload["task"]["processing_layers"]["judgement"]["layer"] == "nlp"
    assert payload["task"]["judgement_rubric"]["rubric_id"] == "nlp_bounded_judgement_v1"
    assert payload["judgement_policy"]["allowed_output_statuses"] == ["abstain", "partial"]
    assert payload["judgement_policy"]["confidence_ceiling"] == 0.7
    assert payload["evidence_packet"]["evidence_ids"] == ["ev_1"]
    assert payload["evidence_packet"]["evidence_items"][0]["evidence_id"] == "ev_1"
    assert payload["retrieval_context"]["primary_clause"]["clause_id"] == "Q09"
    assert payload["retrieval_context"]["primary_clause"]["catalog_record_hash"]
    assert "subset of evidence_packet.evidence_ids" in payload["evidence_packet"]["citation_rule"]
    assert payload["required_response_json"]["reference"] == "GIGW 3.0 Quality Guideline 9"
    assert "0.700" in payload["required_response_json"]["confidence"]
    assert payload["required_response_schema"]["properties"]["status"]["enum"] == ["abstain", "partial"]
    assert payload["required_response_schema"]["properties"]["evidence_ids"]["items"]["enum"] == ["ev_1"]


def test_model_request_payload_preserves_visual_inputs_for_vlm_tasks() -> None:
    task = {
        **_task(),
        "primary_method": "vlm",
        "visual_inputs": [
            {
                "input_id": "vlm_input_001",
                "screenshot_path": "data/audit_artifacts/run/home.png",
                "page_url": "https://example.gov.in/",
            }
        ],
    }

    payload = build_model_request_payload(task)

    assert payload["task"]["primary_method"] == "vlm"
    assert payload["evidence_packet"]["visual_input_ids"] == ["vlm_input_001"]
    assert payload["evidence_packet"]["visual_inputs"][0]["input_id"] == "vlm_input_001"
    assert payload["evidence_packet"]["visual_inputs"][0]["image_transfer"]["embedded"] is False
    assert payload["evidence_packet"]["visual_inputs"][0]["image_transfer"]["reason"] == "screenshot_file_not_found"
    assert "visual_input_ids must be a non-empty" in payload["evidence_packet"]["visual_citation_rule"]
    assert "visual_input_ids" in payload["required_response_json"]
    assert "screenshots/visual inputs" in payload["judgement_policy"]["abstention_required_when"][2]


def test_model_request_payload_reuses_task_retrieval_context_when_available() -> None:
    task = {
        **_task(),
        "retrieval_context": {
            "schema_version": "1.0",
            "target_clause_id": "Q09",
            "primary_clause": {
                "clause_id": "Q09",
                "statement": "Pinned official context from task artifact.",
                "catalog_record_hash": "task-context-hash",
            },
            "related_clauses": [],
            "retrieval_policy": "Pinned test retrieval context.",
        },
    }

    payload = build_model_request_payload(task)

    assert payload["retrieval_context"]["primary_clause"]["statement"] == (
        "Pinned official context from task artifact."
    )
    assert payload["retrieval_context"]["retrieval_policy"] == "Pinned test retrieval context."


def test_model_request_payload_embeds_available_visual_input(monkeypatch, tmp_path) -> None:
    from app.core.config import reset_settings_cache

    reset_settings_cache()
    monkeypatch.setenv("GIGW_AUDITOR_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    screenshot = tmp_path / "artifacts" / "run" / "home.png"
    screenshot.parent.mkdir(parents=True)
    screenshot.write_bytes(PNG_1X1)

    task = {
        **_task(),
        "primary_method": "vlm",
        "visual_inputs": [
            {
                "input_id": "vlm_input_001",
                "screenshot_path": str(screenshot),
                "page_url": "https://example.gov.in/",
            }
        ],
    }

    payload = build_model_request_payload(task)
    visual_input = payload["evidence_packet"]["visual_inputs"][0]

    assert visual_input["image_transfer"]["embedded"] is True
    assert visual_input["image_transfer"]["data_url"].startswith("data:image/png;base64,")
    assert visual_input["image_transfer"]["sha256"]

    reset_settings_cache()
