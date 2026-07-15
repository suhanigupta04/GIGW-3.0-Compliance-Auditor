import json
from pathlib import Path

from app.ai.adapters import (
    AbstainingAIAdapter,
    HttpJsonAIAdapter,
    OllamaJsonAIAdapter,
    OllamaVisionJsonAIAdapter,
)
from app.ai.local_visual import LocalVisualEvidenceAdapter
from app.core.config import AppSettings


PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
    b"\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
    b"\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
    b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _settings(tmp_path: Path) -> AppSettings:
    return AppSettings(
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        audit_db_path=tmp_path / "data" / "audit.sqlite3",
        artifact_root=tmp_path / "data" / "audit_artifacts",
        crawler_user_agent="test-agent",
        job_max_workers=1,
        job_max_pending=1,
        ai_adapter="ollama_vision_json",
        ai_endpoint_url="http://127.0.0.1:11434",
        ai_model_name="llava",
        ai_timeout_seconds=60,
        ai_visual_max_bytes=1024,
    )


def _visual_task(screenshot_path: str) -> dict:
    return {
        "task_id": "ai_task_q01",
        "clause_id": "Q01",
        "domain": "quality",
        "title": "Government emblem/logo prominently displayed",
        "official_statement": "Official visual identity clause fixture.",
        "evaluator_action": "Evaluate the homepage screenshot.",
        "reference": "GIGW 3.0 Quality Guideline 1",
        "guideline_version": "GIGW 3.0",
        "catalog_record_hash": "hash",
        "primary_method": "vlm",
        "ai_roles": ["vlm_judgement"],
        "evidence_ids": ["ev_1"],
        "evidence_items": [{"evidence_id": "ev_1", "summary": "Homepage screenshot captured."}],
        "visual_inputs": [
            {
                "input_id": "vlm_input_001",
                "screenshot_path": screenshot_path,
                "page_url": "https://example.gov.in/",
            }
        ],
        "execution_allowed": True,
        "final_judgement_allowed": False,
        "allowed_final_statuses": [],
        "allowed_output_statuses": ["abstain", "partial"],
        "confidence_ceiling": 0.7,
    }


def test_abstaining_adapter_includes_empty_visual_citations_for_visual_tasks() -> None:
    candidate = AbstainingAIAdapter().generate(
        {
            "task_id": "ai_task_q01",
            "clause_id": "Q01",
            "reference": "GIGW 3.0 Quality Guideline 1",
            "visual_inputs": [{"input_id": "vlm_input_001"}],
        }
    )

    assert candidate["status"] == "abstain"
    assert candidate["visual_input_ids"] == []


def test_http_json_adapter_sends_structured_model_request(monkeypatch) -> None:
    captured = {}

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "task_id": "ai_task_q09",
                "clause_id": "Q09",
                "status": "abstain",
                "confidence": 0.0,
                "reference": "GIGW 3.0 Quality Guideline 9",
                "evidence_ids": [],
                "reasoning_summary": "Insufficient evidence.",
            }

    def fake_post(url, json, timeout):  # noqa: ANN001 - mirrors requests.post.
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("app.ai.adapters.requests.post", fake_post)
    adapter = HttpJsonAIAdapter(
        endpoint_url="http://127.0.0.1:9000/gigw",
        model_name="local-gigw-model",
        timeout_seconds=12,
    )

    candidate = adapter.generate(
        {
            "task_id": "ai_task_q09",
            "clause_id": "Q09",
            "domain": "quality",
            "title": "About us",
            "official_statement": "Official clause fixture.",
            "evaluator_action": "Evaluate fixture.",
            "reference": "GIGW 3.0 Quality Guideline 9",
            "guideline_version": "GIGW 3.0",
            "catalog_record_hash": "hash",
            "primary_method": "nlp",
            "ai_roles": ["nlp_judgement"],
            "evidence_ids": ["ev_1"],
            "evidence_items": [{"evidence_id": "ev_1", "summary": "Evidence."}],
            "visual_inputs": [],
            "execution_allowed": True,
            "final_judgement_allowed": False,
            "allowed_final_statuses": [],
            "allowed_output_statuses": ["abstain", "partial"],
            "confidence_ceiling": 0.7,
        }
    )

    assert captured["url"] == "http://127.0.0.1:9000/gigw"
    assert captured["timeout"] == 12
    assert captured["json"]["model"] == "local-gigw-model"
    assert captured["json"]["request"]["task"]["clause_id"] == "Q09"
    assert captured["json"]["request"]["evidence_packet"]["evidence_ids"] == ["ev_1"]
    assert captured["json"]["response_contract"]["reference"] == "GIGW 3.0 Quality Guideline 9"
    assert captured["json"]["response_schema"]["properties"]["task_id"]["const"] == "ai_task_q09"
    assert candidate["model_name"] == "local-gigw-model"


def test_ollama_json_adapter_sends_open_source_chat_request(monkeypatch) -> None:
    captured = {}

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "message": {
                    "content": (
                        '{"task_id":"ai_task_q09","clause_id":"Q09","status":"abstain",'
                        '"confidence":0.0,"reference":"GIGW 3.0 Quality Guideline 9",'
                        '"evidence_ids":[],"reasoning_summary":"Insufficient evidence."}'
                    )
                }
            }

    def fake_post(url, json, timeout):  # noqa: ANN001 - mirrors requests.post.
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("app.ai.adapters.requests.post", fake_post)
    adapter = OllamaJsonAIAdapter(
        base_url="http://127.0.0.1:11434",
        model_name="mistral-nemo",
        timeout_seconds=30,
    )

    candidate = adapter.generate(
        {
            "task_id": "ai_task_q09",
            "clause_id": "Q09",
            "domain": "quality",
            "title": "About us",
            "official_statement": "Official clause fixture.",
            "evaluator_action": "Evaluate fixture.",
            "reference": "GIGW 3.0 Quality Guideline 9",
            "guideline_version": "GIGW 3.0",
            "catalog_record_hash": "hash",
            "primary_method": "nlp",
            "ai_roles": ["nlp_judgement"],
            "evidence_ids": ["ev_1"],
            "evidence_items": [{"evidence_id": "ev_1", "summary": "Evidence."}],
            "visual_inputs": [],
            "execution_allowed": True,
            "final_judgement_allowed": False,
            "allowed_final_statuses": [],
            "allowed_output_statuses": ["abstain", "partial"],
            "confidence_ceiling": 0.7,
        }
    )

    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["timeout"] == 30
    assert captured["json"]["model"] == "mistral-nemo"
    assert captured["json"]["format"] == "json"
    assert captured["json"]["stream"] is False
    assert captured["json"]["options"]["temperature"] == 0.0
    assert "response_contract" in captured["json"]["messages"][1]["content"]
    assert candidate["status"] == "abstain"
    assert candidate["model_name"] == "mistral-nemo"
    assert candidate["adapter_id"] == "ollama_json/open_source_local_model"


def test_ollama_vision_json_adapter_sends_screenshot_images(monkeypatch, tmp_path) -> None:
    screenshot = tmp_path / "data" / "audit_artifacts" / "run" / "home.png"
    screenshot.parent.mkdir(parents=True)
    screenshot.write_bytes(PNG_1X1)
    captured = {}

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "message": {
                    "content": (
                        '{"task_id":"ai_task_q01","clause_id":"Q01","status":"partial",'
                        '"confidence":0.4,"reference":"GIGW 3.0 Quality Guideline 1",'
                        '"evidence_ids":["ev_1"],"visual_input_ids":["vlm_input_001"],'
                        '"reasoning_summary":"Screenshot evidence was reviewed."}'
                    )
                }
            }

    def fake_post(url, json, timeout):  # noqa: ANN001 - mirrors requests.post.
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("app.ai.adapters.requests.post", fake_post)
    adapter = OllamaVisionJsonAIAdapter(
        base_url="http://127.0.0.1:11434",
        model_name="llava",
        timeout_seconds=45,
        settings=_settings(tmp_path),
    )

    candidate = adapter.generate(_visual_task(str(screenshot)))
    user_message = captured["json"]["messages"][1]
    user_content = json.loads(user_message["content"])

    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["timeout"] == 45
    assert captured["json"]["model"] == "llava"
    assert captured["json"]["format"] == "json"
    assert len(user_message["images"]) == 1
    assert user_content["visual_image_count"] == 1
    assert "data:image/png;base64" not in user_message["content"]
    assert candidate["status"] == "partial"
    assert candidate["visual_input_ids"] == ["vlm_input_001"]
    assert candidate["adapter_id"] == "ollama_vision_json/open_source_local_vlm"


def test_ollama_vision_json_adapter_abstains_when_visual_image_is_missing(monkeypatch, tmp_path) -> None:
    called = {"post": False}

    def fake_post(url, json, timeout):  # noqa: ANN001 - mirrors requests.post.
        called["post"] = True
        raise AssertionError("missing visual evidence should not call the model")

    monkeypatch.setattr("app.ai.adapters.requests.post", fake_post)
    adapter = OllamaVisionJsonAIAdapter(
        base_url="http://127.0.0.1:11434",
        model_name="llava",
        settings=_settings(tmp_path),
    )

    candidate = adapter.generate(_visual_task(str(tmp_path / "data" / "audit_artifacts" / "missing.png")))

    assert called["post"] is False
    assert candidate["status"] == "abstain"
    assert candidate["visual_input_ids"] == []
    assert "no bounded screenshot image was available" in candidate["reasoning_summary"]


def test_local_visual_adapter_records_screenshot_observation() -> None:
    task = _visual_task("data/audit_artifacts/run/screenshots/home.png")

    candidate = LocalVisualEvidenceAdapter().generate(task)

    assert candidate["status"] == "partial"
    assert candidate["evidence_ids"] == ["ev_1"]
    assert candidate["visual_input_ids"] == ["vlm_input_001"]
    assert candidate["adapter_id"] == "local_visual/screenshot_evidence_mapping"


def test_local_visual_adapter_emits_authorized_direct_visual_failure() -> None:
    task = {
        **_visual_task("data/benchmarks/visual_assets/a12_colour_only_fail.png"),
        "task_id": "ai_task_a12",
        "clause_id": "A12",
        "reference": "GIGW 3.0 Accessibility Guideline 12",
        "allowed_output_statuses": ["abstain", "partial", "fail"],
        "allowed_final_statuses": ["fail"],
        "final_judgement_allowed": True,
    }

    candidate = LocalVisualEvidenceAdapter().generate(task)

    assert candidate["status"] == "fail"
    assert candidate["visual_input_ids"] == ["vlm_input_001"]
