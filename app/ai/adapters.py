from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urljoin

import requests

from app.ai.prompting import build_model_request_payload
from app.ai.visual_payload import data_url_to_base64_image
from app.core.config import AppSettings


class AIAdapter(Protocol):
    """Model adapter interface for evidence-bound AI audit tasks."""

    adapter_id: str

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        """Return a candidate judgement for one AI task."""


@dataclass(frozen=True)
class AbstainingAIAdapter:
    """Fail-closed adapter used when no production model is configured."""

    adapter_id: str = "abstain/no_model_configured"
    model_name: str = "no_model_configured"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        candidate = {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": "abstain",
            "confidence": 0.0,
            "reference": task.get("reference"),
            "evidence_ids": [],
            "reasoning_summary": "No AI model adapter is configured for this audit run.",
            "model_name": self.model_name,
        }
        if task.get("visual_inputs"):
            candidate["visual_input_ids"] = []
        return candidate


@dataclass(frozen=True)
class StaticCandidateAIAdapter:
    """Deterministic adapter for tests and offline validation fixtures."""

    candidates_by_task_id: dict[str, dict[str, Any]]
    adapter_id: str = "static/test_candidates"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        task_id = str(task.get("task_id") or "")
        candidate = self.candidates_by_task_id.get(task_id)
        if candidate is None:
            return AbstainingAIAdapter(adapter_id=self.adapter_id).generate(task)
        return dict(candidate)


@dataclass(frozen=True)
class HttpJsonAIAdapter:
    """Optional JSON-over-HTTP adapter for a local or hosted model service.

    The endpoint is expected to return a JSON object matching the AI candidate
    contract. The runner still validates every response before accepting it.
    """

    endpoint_url: str
    model_name: str
    timeout_seconds: float = 60.0
    adapter_id: str = "http_json/model_adapter"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        request_payload = build_model_request_payload(task)
        response = requests.post(
            self.endpoint_url,
            json={
                "model": self.model_name,
                "request": request_payload,
                "task": request_payload["task"],
                "response_contract": request_payload["required_response_json"],
                "response_schema": request_payload["required_response_schema"],
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("AI adapter response must be a JSON object.")
        payload.setdefault("model_name", self.model_name)
        return payload


def _strip_json_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[0].strip().startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def _json_object_from_text(text: str) -> dict[str, Any]:
    try:
        payload = json.loads(_strip_json_code_fence(text))
    except json.JSONDecodeError as error:
        raise ValueError("Model response content was not a JSON object.") from error
    if not isinstance(payload, dict):
        raise ValueError("Model response content must be a JSON object.")
    return payload


def _candidate_from_ollama_response(payload: dict[str, Any]) -> dict[str, Any]:
    message = payload.get("message") or {}
    content = message.get("content") if isinstance(message, dict) else None
    if not content and isinstance(payload.get("response"), str):
        content = payload.get("response")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Ollama response did not contain message.content JSON.")
    return _json_object_from_text(content)


def _is_visual_task(task: dict[str, Any]) -> bool:
    primary_method = str(task.get("primary_method") or "").lower()
    roles = [str(role).lower() for role in task.get("ai_roles") or []]
    return primary_method == "vlm" or any("vlm" in role or "visual" in role for role in roles)


def _abstain_candidate(
    task: dict[str, Any],
    *,
    adapter_id: str,
    model_name: str,
    reason: str,
) -> dict[str, Any]:
    candidate = {
        "task_id": task.get("task_id"),
        "clause_id": task.get("clause_id"),
        "status": "abstain",
        "confidence": 0.0,
        "reference": task.get("reference"),
        "evidence_ids": [],
        "reasoning_summary": reason,
        "model_name": model_name,
        "adapter_id": adapter_id,
    }
    if task.get("visual_inputs") or _is_visual_task(task):
        candidate["visual_input_ids"] = []
    return candidate


def _strip_visual_bytes_from_request(request_payload: dict[str, Any]) -> dict[str, Any]:
    """Keep visual metadata in the text prompt while sending image bytes separately."""

    sanitized = dict(request_payload)
    evidence_packet = dict(sanitized.get("evidence_packet") or {})
    visual_inputs = []
    for visual_input in evidence_packet.get("visual_inputs") or []:
        if not isinstance(visual_input, dict):
            continue
        copied_visual = dict(visual_input)
        image_transfer = dict(copied_visual.get("image_transfer") or {})
        image_transfer.pop("data_url", None)
        copied_visual["image_transfer"] = image_transfer
        visual_inputs.append(copied_visual)
    evidence_packet["visual_inputs"] = visual_inputs
    sanitized["evidence_packet"] = evidence_packet
    return sanitized


@dataclass(frozen=True)
class OllamaJsonAIAdapter:
    """Open-source local model adapter for Ollama-compatible chat APIs.

    The adapter asks for strict JSON and returns only the parsed candidate.
    Validation is intentionally left to the runner, so the same benchmark and
    evidence-citation gate applies to local open-source models and hosted models.
    """

    base_url: str = "http://127.0.0.1:11434"
    model_name: str = "llama3.1"
    timeout_seconds: float = 120.0
    temperature: float = 0.0
    adapter_id: str = "ollama_json/open_source_local_model"

    @property
    def chat_url(self) -> str:
        base = self.base_url.rstrip("/") + "/"
        return urljoin(base, "api/chat")

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        request_payload = build_model_request_payload(task)
        response = requests.post(
            self.chat_url,
            json={
                "model": self.model_name,
                "stream": False,
                "format": "json",
                "options": {"temperature": self.temperature},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are an evidence-bound GIGW compliance audit model. "
                            "Return only one JSON object matching the supplied response_contract. "
                            "Do not cite evidence or visual inputs outside the supplied task packet."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "request": request_payload,
                                "task": request_payload["task"],
                                "response_contract": request_payload["required_response_json"],
                                "response_schema": request_payload["required_response_schema"],
                            },
                            ensure_ascii=True,
                        ),
                    },
                ],
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Ollama response must be a JSON object.")

        candidate = _candidate_from_ollama_response(payload)
        candidate.setdefault("model_name", self.model_name)
        candidate.setdefault("adapter_id", self.adapter_id)
        return candidate


@dataclass(frozen=True)
class OllamaVisionJsonAIAdapter:
    """Open-source local adapter for Ollama-compatible vision chat models.

    The adapter embeds only bounded project/artifact screenshots and passes them
    through Ollama's `images` field. If a visual task has no usable screenshot,
    it abstains before contacting the model so no visual compliance finding can
    be produced from missing evidence.
    """

    base_url: str = "http://127.0.0.1:11434"
    model_name: str = "llava"
    timeout_seconds: float = 120.0
    temperature: float = 0.0
    adapter_id: str = "ollama_vision_json/open_source_local_vlm"
    settings: AppSettings | None = None

    @property
    def chat_url(self) -> str:
        base = self.base_url.rstrip("/") + "/"
        return urljoin(base, "api/chat")

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        request_payload = build_model_request_payload(task, settings=self.settings)
        visual_inputs = request_payload.get("evidence_packet", {}).get("visual_inputs") or []
        ollama_images: list[str] = []
        packaging_failures: list[str] = []
        for visual_input in visual_inputs:
            if not isinstance(visual_input, dict):
                continue
            input_id = str(visual_input.get("input_id") or "unknown_visual_input")
            image_transfer = visual_input.get("image_transfer") or {}
            if not isinstance(image_transfer, dict):
                packaging_failures.append(f"{input_id}: missing image_transfer metadata")
                continue
            if image_transfer.get("embedded") is True and image_transfer.get("data_url"):
                try:
                    ollama_images.append(data_url_to_base64_image(str(image_transfer["data_url"])))
                except ValueError as error:
                    packaging_failures.append(f"{input_id}: {error}")
                continue
            reason = image_transfer.get("reason") or "image_not_embedded"
            packaging_failures.append(f"{input_id}: {reason}")

        if _is_visual_task(task) and not ollama_images:
            detail = "; ".join(packaging_failures) if packaging_failures else "no visual inputs supplied"
            return _abstain_candidate(
                task,
                adapter_id=self.adapter_id,
                model_name=self.model_name,
                reason=f"Visual task could not run because no bounded screenshot image was available: {detail}.",
            )

        sanitized_request = _strip_visual_bytes_from_request(request_payload)
        user_message: dict[str, Any] = {
            "role": "user",
            "content": json.dumps(
                {
                    "request": sanitized_request,
                    "task": sanitized_request["task"],
                    "response_contract": sanitized_request["required_response_json"],
                    "response_schema": sanitized_request["required_response_schema"],
                    "visual_image_count": len(ollama_images),
                },
                ensure_ascii=True,
            ),
        }
        if ollama_images:
            user_message["images"] = ollama_images

        response = requests.post(
            self.chat_url,
            json={
                "model": self.model_name,
                "stream": False,
                "format": "json",
                "options": {"temperature": self.temperature},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are an evidence-bound GIGW visual compliance audit model. "
                            "Return only one JSON object matching the supplied response_contract. "
                            "Use screenshots only through supplied visual_input_ids. "
                            "Do not cite evidence or visual inputs outside the supplied task packet."
                        ),
                    },
                    user_message,
                ],
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Ollama vision response must be a JSON object.")

        candidate = _candidate_from_ollama_response(payload)
        candidate.setdefault("model_name", self.model_name)
        candidate.setdefault("adapter_id", self.adapter_id)
        return candidate
