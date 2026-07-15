from dataclasses import dataclass
from typing import Any

from app.ai.layered import LayeredAIAdapter


@dataclass(frozen=True)
class FakeAdapter:
    adapter_id: str
    status: str = "abstain"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": self.status,
            "confidence": 0.0,
            "reference": task.get("reference"),
            "evidence_ids": [],
            "reasoning_summary": self.adapter_id,
        }


def _task(layer: str) -> dict[str, Any]:
    return {
        "task_id": f"task_{layer}",
        "clause_id": "Q09" if layer == "nlp" else "Q01",
        "reference": "GIGW 3.0 fixture",
        "primary_method": layer,
        "processing_layers": {"judgement": {"layer": layer, "enabled": True}},
    }


def test_layered_ai_adapter_routes_by_judgement_layer() -> None:
    adapter = LayeredAIAdapter(
        routes={
            "nlp": FakeAdapter("fake/nlp"),
            "vlm": FakeAdapter("fake/vlm"),
        }
    )

    nlp_candidate = adapter.generate(_task("nlp"))
    vlm_candidate = adapter.generate(_task("vlm"))

    assert nlp_candidate["adapter_id"] == "fake/nlp"
    assert nlp_candidate["routed_judgement_layer"] == "nlp"
    assert nlp_candidate["reasoning_summary"] == "fake/nlp"
    assert vlm_candidate["adapter_id"] == "fake/vlm"
    assert vlm_candidate["routed_judgement_layer"] == "vlm"
    assert vlm_candidate["reasoning_summary"] == "fake/vlm"


def test_layered_ai_adapter_abstains_for_unconfigured_layer() -> None:
    adapter = LayeredAIAdapter(routes={"nlp": FakeAdapter("fake/nlp")})

    candidate = adapter.generate(_task("browser_automation"))

    assert candidate["status"] == "abstain"
    assert candidate["adapter_id"] == "abstain/no_layer_adapter_configured"
    assert candidate["routed_judgement_layer"] == "browser_automation"
