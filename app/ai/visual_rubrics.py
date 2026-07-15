from __future__ import annotations

from typing import Any


VISUAL_JUDGEMENT_RUBRICS: dict[str, dict[str, Any]] = {
    "Q01": {
        "rubric_id": "q01_government_visual_identity_v1",
        "judgement_layer": "vlm",
        "clause_scope": (
            "Homepage government emblem/logo prominence, correct visual-identity placement, "
            "and supporting DOM alt-text evidence."
        ),
        "must_inspect": [
            "Whether a government emblem, logo, or official visual identity is visible in the screenshot.",
            "Whether the visual identity is prominent enough to be noticed on the homepage.",
            "Whether the emblem/logo appears in a header or other expected identity area rather than hidden in content.",
            "Whether cited DOM/image evidence supports the screenshot observation.",
        ],
        "must_not_claim": [
            "Do not certify exact official colour, ratio, or legal emblem correctness from screenshot alone.",
            "Do not pass the clause without cited screenshot input IDs and supporting evidence IDs.",
            "Do not infer government authenticity from domain name alone.",
        ],
        "non_abstain_requirements": [
            "Cite at least one visual_input_id from the task.",
            "Cite at least one evidence_id from the task.",
            "Explain only the bounded visual observation visible in supplied screenshots.",
        ],
    },
    "Q02": {
        "rubric_id": "q02_ownership_information_v1",
        "judgement_layer": "vlm",
        "clause_scope": (
            "Rendered ownership/department identity visibility on homepage and important entry-page screenshots, "
            "supported by DOM text evidence."
        ),
        "must_inspect": [
            "Whether the owning government organisation or department name is visibly presented.",
            "Whether the ownership text appears in a persistent header, footer, title area, or equivalent context.",
            "Whether important sampled pages provide enough standalone context to identify ownership.",
            "Whether cited DOM text evidence supports the rendered screenshot observation.",
        ],
        "must_not_claim": [
            "Do not certify that the named organisation is legally correct without authoritative backend or official source evidence.",
            "Do not pass the full site from one screenshot unless the execution plan explicitly allows final judgement.",
            "Do not treat a generic word such as government or India as sufficient ownership proof by itself.",
        ],
        "non_abstain_requirements": [
            "Cite at least one visual_input_id from the task.",
            "Cite at least one evidence_id from the task.",
            "State whether the output is only a bounded rendered-visibility observation.",
        ],
    },
}


def visual_judgement_rubric_for_clause(clause_id: str) -> dict[str, Any]:
    """Return a clause-specific visual rubric or a conservative generic VLM rubric."""

    rubric = VISUAL_JUDGEMENT_RUBRICS.get(str(clause_id))
    if rubric:
        return dict(rubric)
    return {
        "rubric_id": "generic_visual_judgement_v1",
        "judgement_layer": "vlm",
        "clause_scope": "Bounded visual judgement using only task-provided screenshots and evidence.",
        "must_inspect": [
            "Inspect only the supplied screenshots and cited task evidence.",
            "Identify visible evidence relevant to the official clause statement.",
        ],
        "must_not_claim": [
            "Do not issue final compliance status unless the task explicitly allows it.",
            "Do not cite screenshots, pages, or facts outside the task packet.",
        ],
        "non_abstain_requirements": [
            "Cite at least one visual_input_id from the task.",
            "Cite at least one evidence_id from the task.",
        ],
    }
