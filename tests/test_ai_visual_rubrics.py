from app.ai.visual_rubrics import visual_judgement_rubric_for_clause


def test_q01_visual_rubric_targets_homepage_identity_prominence() -> None:
    rubric = visual_judgement_rubric_for_clause("Q01")

    assert rubric["rubric_id"] == "q01_government_visual_identity_v1"
    assert rubric["judgement_layer"] == "vlm"
    assert "Homepage government emblem/logo" in rubric["clause_scope"]
    assert any("prominent" in item for item in rubric["must_inspect"])
    assert any("domain name alone" in item for item in rubric["must_not_claim"])


def test_q02_visual_rubric_targets_rendered_ownership_context() -> None:
    rubric = visual_judgement_rubric_for_clause("Q02")

    assert rubric["rubric_id"] == "q02_ownership_information_v1"
    assert rubric["judgement_layer"] == "vlm"
    assert "ownership/department identity" in rubric["clause_scope"]
    assert any("persistent header" in item for item in rubric["must_inspect"])
    assert any("generic word" in item for item in rubric["must_not_claim"])


def test_unknown_visual_clause_gets_conservative_generic_rubric() -> None:
    rubric = visual_judgement_rubric_for_clause("A16")

    assert rubric["rubric_id"] == "generic_visual_judgement_v1"
    assert rubric["judgement_layer"] == "vlm"
    assert any("Do not issue final compliance status" in item for item in rubric["must_not_claim"])
