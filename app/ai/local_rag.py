from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.ai.local_nlp import LocalNLPBoundedAdapter
from app.ai.provenance import stable_json_hash
from app.ai.retrieval import build_task_retrieval_context


def _primary_clause_matches_task(
    task: dict[str, Any],
    retrieval_context: dict[str, Any],
) -> tuple[bool, str]:
    primary_clause = retrieval_context.get("primary_clause")
    if not isinstance(primary_clause, dict):
        return False, "Official retrieval context did not include a primary clause."

    task_clause_id = str(task.get("clause_id") or "")
    if primary_clause.get("clause_id") != task_clause_id:
        return False, "Official retrieval context primary clause did not match the task clause."

    task_reference = str(task.get("reference") or "").strip()
    primary_reference = str(primary_clause.get("gigw_reference") or "").strip()
    if task_reference and primary_reference and task_reference != primary_reference:
        return False, "Task reference did not match the official retrieved GIGW reference."

    task_hash = str(task.get("catalog_record_hash") or "").strip()
    primary_hash = str(primary_clause.get("catalog_record_hash") or "").strip()
    if task_hash and primary_hash and task_hash != primary_hash:
        return False, "Task catalog hash did not match the official retrieved clause hash."

    return True, ""


@dataclass(frozen=True)
class LocalRAGBoundedAdapter:
    """Catalog-grounded local RAG adapter for bounded AI task execution.

    This adapter is intentionally conservative. It does not perform free-form
    generation and does not issue final compliance judgements. It first verifies
    that the task is grounded to the official local GIGW catalog retrieval
    context, then delegates evidence signal extraction to the local NLP adapter.
    """

    adapter_id: str = "local_rag/catalog_grounded_text_signal"
    model_name: str = "local_rag_catalog_grounded_text_signal_v1"
    top_k: int = 5

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        retrieval_context = task.get("retrieval_context") or build_task_retrieval_context(task, top_k=self.top_k)
        matches, mismatch_reason = _primary_clause_matches_task(task, retrieval_context)
        if not matches:
            return self._abstain(task, mismatch_reason, retrieval_context)

        candidate = LocalNLPBoundedAdapter().generate(task)
        if candidate.get("status") == "abstain":
            return {
                **candidate,
                "model_name": self.model_name,
                "retrieval_context_hash": stable_json_hash(retrieval_context),
                "retrieval_policy": retrieval_context.get("retrieval_policy"),
                "reasoning_summary": (
                    "RAG grounding succeeded against the official local clause catalog, "
                    f"but the bounded local NLP signal abstained: {candidate.get('reasoning_summary')}"
                ),
            }

        primary_clause = retrieval_context["primary_clause"]
        return {
            **candidate,
            "model_name": self.model_name,
            "retrieval_context_hash": stable_json_hash(retrieval_context),
            "retrieved_primary_clause_id": primary_clause.get("clause_id"),
            "retrieved_catalog_record_hash": primary_clause.get("catalog_record_hash"),
            "retrieval_policy": retrieval_context.get("retrieval_policy"),
            "reasoning_summary": (
                "RAG-grounded against the official local GIGW catalog record "
                f"{primary_clause.get('clause_id')} ({primary_clause.get('gigw_reference')}). "
                f"{candidate.get('reasoning_summary')}"
            ),
            "recommended_action": (
                "Use this as a bounded catalog-grounded processing signal. Keep final "
                "pass/fail blocked until calibrated model benchmarks approve final judgement."
            ),
        }

    def _abstain(
        self,
        task: dict[str, Any],
        reason: str,
        retrieval_context: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": "abstain",
            "confidence": 0.0,
            "reference": task.get("reference"),
            "evidence_ids": [],
            "reasoning_summary": reason,
            "model_name": self.model_name,
            "retrieval_context_hash": stable_json_hash(retrieval_context),
            "retrieval_policy": retrieval_context.get("retrieval_policy"),
        }
