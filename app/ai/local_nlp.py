from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.knowledge.automation_matrix import load_automation_matrix
from app.knowledge.clauses_loader import get_clause_catalog


TEXTUAL_HINTS = (
    "text",
    "title",
    "heading",
    "description",
    "content",
    "summary",
    "link",
    "label",
    "paragraph",
    "visible",
)
MAX_CITED_EVIDENCE = 5
MIN_TEXT_CHARS = 40
MAX_CONFIDENCE = 0.6


@dataclass(frozen=True)
class ClauseNLPProfile:
    clause_id: str
    label: str
    required_term_groups: tuple[tuple[str, ...], ...] = field(default_factory=tuple)
    issue_terms: tuple[str, ...] = field(default_factory=tuple)
    min_matching_groups: int | None = None
    text_evidence_only: bool = False


@dataclass(frozen=True)
class LocalNLPProfileValidationResult:
    valid: bool
    errors: list[str]
    warnings: list[str]
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": self.summary,
        }


CLAUSE_PROFILES: dict[str, ClauseNLPProfile] = {
    "Q03": ClauseNLPProfile(
        clause_id="Q03",
        label="source attribution for reproduced material",
        required_term_groups=(
            ("source", "courtesy", "reproduced", "adapted", "copyright", "owner", "published by", "issued by"),
            ("document", "report", "pdf", "content", "material", "data", "publication"),
        ),
        min_matching_groups=1,
    ),
    "Q06": ClauseNLPProfile(
        clause_id="Q06",
        label="downloadable material metadata",
        required_term_groups=(
            ("download", "document", "file", "pdf", "form", "brochure"),
            ("size", "kb", "mb", "format", "pdf", "doc", "xlsx"),
            ("instruction", "open", "view", "usage", "how to", "download"),
        ),
        min_matching_groups=2,
    ),
    "Q07": ClauseNLPProfile(
        clause_id="Q07",
        label="scheme/service/notice required attributes",
        required_term_groups=(
            ("scheme", "service", "notice", "circular", "notification", "form", "recruitment"),
            ("title", "name", "subject"),
            ("purpose", "procedure", "apply", "eligibility", "validity", "last date"),
        ),
        min_matching_groups=2,
    ),
    "Q08": ClauseNLPProfile(
        clause_id="Q08",
        label="time-sensitive content expiry and archive signals",
        required_term_groups=(
            ("announcement", "tender", "recruitment", "news", "notice", "event"),
            ("published", "date", "last date", "valid", "expiry", "archive", "closed"),
        ),
        min_matching_groups=1,
    ),
    "Q09": ClauseNLPProfile(
        clause_id="Q09",
        label="About Us organisation information",
        required_term_groups=(
            ("about", "about us", "organisation", "organization", "department", "ministry"),
            ("citizen", "service", "scheme", "mission", "vision", "mandate", "objective", "function"),
        ),
    ),
    "Q10": ClauseNLPProfile(
        clause_id="Q10",
        label="Contact Us details",
        required_term_groups=(
            ("contact", "contact us", "who's who", "who is who", "directory"),
            ("email", "@", "phone", "telephone", "fax", "address", "timing", "office"),
        ),
    ),
    "Q14": ClauseNLPProfile(
        clause_id="Q14",
        label="Help section linkage",
        required_term_groups=(
            ("help", "helpdesk", "support", "assistance", "faq", "frequently asked"),
            ("link", "page", "section", "navigation", "menu", "footer", "header"),
        ),
    ),
    "Q18": ClauseNLPProfile(
        clause_id="Q18",
        label="minimum homepage/subpage content signals",
        required_term_groups=(
            ("home", "homepage", "main", "portal", "landing"),
            ("about", "contact", "services", "schemes", "forms", "feedback", "sitemap"),
            ("department", "ministry", "organisation", "organization", "citizen", "public"),
        ),
        min_matching_groups=2,
    ),
    "Q24": ClauseNLPProfile(
        clause_id="Q24",
        label="social media presence signals",
        required_term_groups=(
            ("social", "media", "facebook", "twitter", "x.com", "youtube", "instagram", "linkedin"),
            ("official", "profile", "handle", "follow", "share", "channel"),
        ),
        min_matching_groups=1,
    ),
    "Q25": ClauseNLPProfile(
        clause_id="Q25",
        label="text corpus for spelling and grammar analysis",
        text_evidence_only=True,
    ),
    "A09": ClauseNLPProfile(
        clause_id="A09",
        label="sensory-only instruction risk indicators",
        issue_terms=(
            "red button",
            "green button",
            "blue button",
            "left button",
            "right button",
            "above link",
            "below link",
            "shown in red",
            "shown in green",
            "click the image",
            "as shown",
            "see the icon",
        ),
    ),
    "A30": ClauseNLPProfile(
        clause_id="A30",
        label="generic link-purpose issue indicators",
        issue_terms=(
            "click here",
            "read more",
            "know more",
            "more details",
            "view details",
            "download here",
        ),
    ),
    "A32": ClauseNLPProfile(
        clause_id="A32",
        label="heading and label topic-purpose signals",
        required_term_groups=(
            ("heading", "title", "section", "label", "field", "form"),
            ("purpose", "topic", "name", "service", "scheme", "contact", "search", "feedback"),
        ),
        min_matching_groups=1,
    ),
    "A39": ClauseNLPProfile(
        clause_id="A39",
        label="passage language-change indicators",
        required_term_groups=(
            ("lang", "language", "hindi", "english", "regional", "unicode"),
            ("passage", "phrase", "caption", "translation", "content", "text"),
        ),
        min_matching_groups=1,
    ),
    "A43": ClauseNLPProfile(
        clause_id="A43",
        label="consistent component-identification signals",
        required_term_groups=(
            ("link", "button", "menu", "navigation", "component", "label"),
            ("same", "consistent", "repeated", "common", "function", "destination"),
        ),
        min_matching_groups=1,
    ),
    "A44": ClauseNLPProfile(
        clause_id="A44",
        label="input-error text identification signals",
        required_term_groups=(
            ("error", "invalid", "required", "mandatory", "incorrect", "missing"),
            ("field", "input", "form", "email", "password", "captcha", "mobile"),
        ),
        min_matching_groups=1,
    ),
    "A46": ClauseNLPProfile(
        clause_id="A46",
        label="input-error correction suggestion signals",
        required_term_groups=(
            ("correct", "correction", "suggestion", "format", "example", "enter", "valid"),
            ("error", "invalid", "required", "field", "input", "form"),
        ),
        min_matching_groups=1,
    ),
    "L01": ClauseNLPProfile(
        clause_id="L01",
        label="information architecture and navigation evidence",
        required_term_groups=(
            ("sitemap", "site map", "navigation", "menu", "links", "homepage"),
            ("section", "category", "service", "scheme", "department", "information"),
        ),
        min_matching_groups=1,
    ),
    "L08": ClauseNLPProfile(
        clause_id="L08",
        label="under-construction page indicators",
        issue_terms=(
            "under construction",
            "coming soon",
            "work in progress",
            "page under maintenance",
            "content awaited",
            "to be updated",
        ),
    ),
    "L09": ClauseNLPProfile(
        clause_id="L09",
        label="text corpus for spelling mistake analysis",
        text_evidence_only=True,
    ),
    "L10": ClauseNLPProfile(
        clause_id="L10",
        label="bilingual Unicode and language-pair signals",
        required_term_groups=(
            ("hindi", "english", "language", "unicode", "bilingual", "translation"),
            ("content", "page", "text", "version", "link"),
        ),
        min_matching_groups=1,
    ),
}


def validate_local_nlp_profiles(
    profiles: dict[str, ClauseNLPProfile] | None = None,
    matrix: dict[str, Any] | None = None,
) -> LocalNLPProfileValidationResult:
    profiles = profiles or CLAUSE_PROFILES
    matrix = matrix or load_automation_matrix()
    catalog_ids = {clause.clause_id for clause in get_clause_catalog().all()}
    matrix_by_clause = {
        str(entry.get("clause_id")): entry
        for entry in matrix.get("entries") or []
        if isinstance(entry, dict) and entry.get("clause_id")
    }
    errors: list[str] = []
    warnings: list[str] = []

    for clause_id, profile in sorted(profiles.items()):
        if clause_id != profile.clause_id:
            errors.append(f"{clause_id}: profile key does not match profile.clause_id.")
        if clause_id not in catalog_ids:
            errors.append(f"{clause_id}: profile clause is not in the official catalog.")
            continue
        matrix_entry = matrix_by_clause.get(clause_id)
        if not matrix_entry:
            errors.append(f"{clause_id}: profile clause is missing from the automation matrix.")
            continue
        ai_roles = {str(role) for role in matrix_entry.get("ai_roles") or []}
        if matrix_entry.get("primary_method") != "nlp" and "nlp_judgement" not in ai_roles:
            errors.append(f"{clause_id}: profile clause is not configured for NLP judgement.")
        if not profile.required_term_groups and not profile.issue_terms and not profile.text_evidence_only:
            errors.append(f"{clause_id}: profile must define required term groups, issue terms or text_evidence_only.")
        configured_modes = sum(
            1
            for configured in (
                bool(profile.required_term_groups),
                bool(profile.issue_terms),
                bool(profile.text_evidence_only),
            )
            if configured
        )
        if configured_modes > 1:
            warnings.append(f"{clause_id}: profile defines more than one matching mode.")

    nlp_matrix_clause_ids = sorted(
        clause_id
        for clause_id, entry in matrix_by_clause.items()
        if entry.get("primary_method") == "nlp"
    )
    missing_profiles = sorted(set(nlp_matrix_clause_ids) - set(profiles))
    if missing_profiles:
        errors.append(
            "Missing local NLP profiles for matrix NLP clauses: "
            + ", ".join(missing_profiles)
        )

    return LocalNLPProfileValidationResult(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        summary={
            "profile_count": len(profiles),
            "profile_clause_ids": sorted(profiles),
            "nlp_matrix_clause_count": len(nlp_matrix_clause_ids),
            "missing_nlp_profile_clause_ids": missing_profiles,
        },
    )


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, bool | int | float):
        return str(value)
    if isinstance(value, list):
        return " ".join(_stringify(item) for item in value)
    if isinstance(value, dict):
        return " ".join(_stringify(item) for item in value.values())
    return " ".join(str(value).split())


def _looks_textual(item: dict[str, Any]) -> bool:
    descriptor = " ".join(
        str(item.get(field) or "").lower()
        for field in ("evidence_type", "source_layer", "key")
    )
    if any(hint in descriptor for hint in TEXTUAL_HINTS):
        return True
    text = _stringify(item.get("summary")) + " " + _stringify(item.get("value"))
    return len(text.strip()) >= MIN_TEXT_CHARS


def _textual_evidence_items(task: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    allowed_ids = {str(evidence_id) for evidence_id in task.get("evidence_ids") or []}
    for item in task.get("evidence_items") or []:
        if not isinstance(item, dict) or not item.get("evidence_id"):
            continue
        if allowed_ids and str(item.get("evidence_id")) not in allowed_ids:
            continue
        if not _looks_textual(item):
            continue
        text = (_stringify(item.get("summary")) + " " + _stringify(item.get("value"))).strip()
        if len(text) < MIN_TEXT_CHARS:
            continue
        items.append({**item, "_local_text": text})
    return items


def _combined_text(items: list[dict[str, Any]]) -> str:
    return " ".join(item.get("_local_text") or "" for item in items).lower()


def _matched_groups(text: str, profile: ClauseNLPProfile) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for terms in profile.required_term_groups:
        matched_terms = sorted({term for term in terms if term in text})
        if matched_terms:
            matches.append({"terms": matched_terms})
    return matches


def _matched_issue_terms(text: str, profile: ClauseNLPProfile) -> list[str]:
    return sorted({term for term in profile.issue_terms if term in text})


def _profile_match(
    task: dict[str, Any],
    items: list[dict[str, Any]],
) -> tuple[ClauseNLPProfile | None, dict[str, Any] | None]:
    profile = CLAUSE_PROFILES.get(str(task.get("clause_id") or ""))
    if not profile:
        return None, None

    text = _combined_text(items)
    if profile.text_evidence_only:
        return profile, {
            "text_evidence_only": True,
            "matched_group_count": 1,
            "required_group_count": 1,
            "text_char_count": len(text),
        }
    issue_terms = _matched_issue_terms(text, profile)
    if profile.issue_terms:
        if not issue_terms:
            return profile, None
        return profile, {
            "matched_issue_terms": issue_terms,
            "matched_group_count": 0,
            "required_group_count": 0,
        }

    matched_groups = _matched_groups(text, profile)
    required_count = len(profile.required_term_groups)
    min_groups = profile.min_matching_groups or required_count
    if len(matched_groups) < min_groups:
        return profile, None
    return profile, {
        "matched_groups": matched_groups,
        "matched_group_count": len(matched_groups),
        "required_group_count": required_count,
    }


def _confidence(task: dict[str, Any], items: list[dict[str, Any]]) -> float:
    ceiling = float(task.get("confidence_ceiling") or 0.0)
    if ceiling <= 0:
        return 0.0
    text_chars = sum(len(item.get("_local_text") or "") for item in items)
    verified_bonus = 0.05 if any(item.get("evidence_quality") == "verified" for item in items) else 0.0
    volume_bonus = min(text_chars / 3000, 0.15)
    multi_source_bonus = min(max(len(items) - 1, 0) * 0.03, 0.09)
    score = 0.35 + volume_bonus + multi_source_bonus + verified_bonus
    return round(min(ceiling, MAX_CONFIDENCE, score), 4)


@dataclass(frozen=True)
class LocalNLPBoundedAdapter:
    """Conservative local NLP signal adapter for evidence-bound tasks.

    This adapter does not use an LLM and does not issue final compliance
    judgements except for task-authorized fail cases where a clause profile has
    direct issue terms. It emits bounded partial observations when textual
    evidence exists for an NLP task and cites the exact evidence IDs used.
    """

    adapter_id: str = "local_nlp/bounded_text_signal"
    model_name: str = "local_nlp_bounded_text_signal_v1"

    def generate(self, task: dict[str, Any]) -> dict[str, Any]:
        if task.get("primary_method") != "nlp" and "nlp_judgement" not in set(
            task.get("ai_roles") or []
        ):
            return self._abstain(task, "Task is not an NLP judgement task.")
        if "partial" not in set(task.get("allowed_output_statuses") or []):
            return self._abstain(task, "Task does not allow bounded NLP observations.")

        items = _textual_evidence_items(task)
        if not items:
            return self._abstain(task, "No sufficient textual evidence was available in the task packet.")
        profile, profile_match = _profile_match(task, items)
        if profile and not profile_match:
            return self._abstain(
                task,
                f"Textual evidence was present, but it did not satisfy the local NLP profile for {profile.label}.",
            )
        if not profile:
            return self._abstain(
                task,
                "No local clause-specific NLP profile is implemented for this task yet.",
            )

        confidence = _confidence(task, items)
        if confidence <= 0:
            return self._abstain(task, "Task confidence ceiling does not allow NLP observation.")

        cited_ids = [str(item["evidence_id"]) for item in items[:MAX_CITED_EVIDENCE]]
        page_count = len({str(item.get("page_url") or "") for item in items if item.get("page_url")})
        matched_issue_terms = (profile_match or {}).get("matched_issue_terms") or []
        if (
            matched_issue_terms
            and "fail" in set(task.get("allowed_output_statuses") or [])
            and "fail" in set(task.get("allowed_final_statuses") or [])
            and task.get("final_judgement_allowed") is True
        ):
            return {
                "task_id": task.get("task_id"),
                "clause_id": task.get("clause_id"),
                "status": "fail",
                "confidence": confidence,
                "reference": task.get("reference"),
                "evidence_ids": cited_ids,
                "reasoning_summary": (
                    f"Local NLP issue-term analysis found direct textual failure signal(s) "
                    f"for profile '{profile.label}' across {len(items)} evidence item(s)"
                    f"{f' and {page_count} page(s)' if page_count else ''}: "
                    + ", ".join(matched_issue_terms)
                    + ". This fail status is emitted only because the task explicitly "
                    "allowed final fail judgement for this benchmark/execution context."
                ),
                "recommended_action": (
                    "Review and replace the cited issue text with accessible, specific, "
                    "clause-compliant wording before accepting the page."
                ),
                "model_name": self.model_name,
            }
        if profile_match and profile_match.get("text_evidence_only"):
            profile_note = (
                f" Profile '{profile.label}' found {profile_match.get('text_char_count', 0)} "
                "characters of bounded text evidence for downstream language analysis."
            )
        elif profile_match and profile_match.get("matched_groups"):
            profile_note = (
                f" Profile '{profile.label}' matched "
                f"{profile_match.get('matched_group_count', 0)}/{profile_match.get('required_group_count', 0)} "
                "required textual signal group(s)."
            )
        elif profile_match:
            profile_note = (
                f" Profile '{profile.label}' matched issue terms: "
                + ", ".join(profile_match.get("matched_issue_terms") or [])
            )
        else:
            profile_note = ""
        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": "partial",
            "confidence": confidence,
            "reference": task.get("reference"),
            "evidence_ids": cited_ids,
            "reasoning_summary": (
                f"Local NLP text-signal analysis found bounded public textual evidence "
                f"for this clause across {len(items)} evidence item(s)"
                f"{f' and {page_count} page(s)' if page_count else ''}. "
                f"{profile_note} "
                "This is not a final compliance judgement; it only confirms that "
                "the cited text evidence is available for semantic review."
            ),
            "recommended_action": (
                "Review the cited text evidence against the official GIGW clause and "
                "use calibrated NLP judgement with separate retrieval-grounded clause context "
                "before issuing final compliance status."
            ),
            "model_name": self.model_name,
        }

    def _abstain(self, task: dict[str, Any], reason: str) -> dict[str, Any]:
        return {
            "task_id": task.get("task_id"),
            "clause_id": task.get("clause_id"),
            "status": "abstain",
            "confidence": 0.0,
            "reference": task.get("reference"),
            "evidence_ids": [],
            "reasoning_summary": reason,
            "model_name": self.model_name,
        }
