from __future__ import annotations

import hashlib
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urldefrag, urlsplit, urlunsplit


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class BrowserObservation:
    observation_id: str
    category: str
    page_url: str | None
    status: str
    summary: str
    related_gigw_clauses: list[str]
    confidence: float
    signals: dict[str, Any] = field(default_factory=dict)
    limitation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "category": self.category,
            "page_url": self.page_url,
            "status": self.status,
            "summary": self.summary,
            "related_gigw_clauses": self.related_gigw_clauses,
            "confidence": self.confidence,
            "signals": self.signals,
            "limitation": self.limitation,
        }


def _page_url(page: dict[str, Any]) -> str | None:
    return page.get("final_url") or page.get("requested_url")


def _normalized_page_url(page: dict[str, Any]) -> str | None:
    # Compare the same requested render target even when engines resolve redirects
    # differently or one engine fails before a final URL is available.
    url = page.get("requested_url") or page.get("final_url")
    if not url:
        return None
    without_fragment, _fragment = urldefrag(str(url))
    parsed = urlsplit(without_fragment)
    if not parsed.scheme or not parsed.netloc:
        return without_fragment
    return urlunsplit(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path or "/",
            parsed.query,
            "",
        )
    )


def _browser_engine(page: dict[str, Any]) -> str:
    renderer = str((page.get("diagnostics") or {}).get("renderer") or "unknown")
    return renderer.removeprefix("playwright.")


def _named_layouts(items: list[dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("name")): dict(item.get("layout") or {})
        for item in items or []
        if isinstance(item, dict) and item.get("name")
    }


def _major_numeric_difference(values: dict[str, int], *, minimum_maximum: int = 10) -> bool:
    if len(values) < 2:
        return False
    minimum = min(values.values())
    maximum = max(values.values())
    if maximum < minimum_maximum:
        return False
    return minimum == 0 or minimum / maximum < 0.5


def _regional_sample_key(sample: dict[str, Any]) -> str:
    text = unicodedata.normalize("NFC", " ".join(str(sample.get("text") or "").split()))
    scripts = ",".join(sorted(str(script) for script in sample.get("scripts") or []))
    return hashlib.sha256(f"{scripts}\n{text}".encode("utf-8")).hexdigest()[:16]


def _regional_text_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    samples = [
        sample
        for sample in page.get("regional_text_evidence") or []
        if isinstance(sample, dict)
    ]
    risky = [
        sample
        for sample in samples
        if sample.get("clipped")
        or sample.get("horizontal_overflow")
        or sample.get("vertical_overflow")
        or int(sample.get("replacement_character_count") or 0) > 0
        or sample.get("declared_font_ready") is False
    ]
    scripts = sorted(
        {
            str(script)
            for sample in samples
            for script in sample.get("scripts") or []
        }
    )
    if not samples:
        status = "not_applicable_observed"
        summary = "No visible Hindi/regional-language script samples were observed in this rendered capture."
    elif risky:
        status = "potential_gap_observed"
        summary = (
            f"{len(risky)} of {len(samples)} visible Hindi/regional-language text sample(s) exposed "
            "font readiness, replacement-character, clipping or overflow signals."
        )
    else:
        status = "evidence_collected"
        summary = (
            f"{len(samples)} visible Hindi/regional-language text sample(s) were captured without an observed "
            "font readiness, replacement-character, clipping or overflow signal."
        )
    return BrowserObservation(
        observation_id=f"BE-REGIONAL-TEXT-{suffix}",
        category="regional_text_rendering",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["Q13", "L10"],
        confidence=0.9 if samples else 0.8,
        signals={
            "browser_engine": _browser_engine(page),
            "sample_count": len(samples),
            "potential_gap_sample_count": len(risky),
            "scripts": scripts,
            "samples": samples,
        },
        limitation=(
            "Computed styles and geometry expose likely font/layout problems but do not identify the actual "
            "fallback glyph font or prove linguistic correctness, content parity, or visual acceptability."
        ),
    )


def _cross_engine_observation(
    page_url: str,
    pages: list[dict[str, Any]],
    suffix: str,
) -> BrowserObservation:
    attempted = {_browser_engine(page): page for page in pages}
    completed = {
        engine: page
        for engine, page in attempted.items()
        if page.get("status") == "completed"
    }
    differences: list[dict[str, Any]] = []
    failed_engines = {
        engine: {
            "status": page.get("status"),
            "error": page.get("error"),
        }
        for engine, page in attempted.items()
        if page.get("status") != "completed"
    }
    if completed and failed_engines:
        differences.append(
            {
                "type": "engine_capture_failure",
                "severity": "strong",
                "engines": failed_engines,
            }
        )

    titles = {
        engine: str(page.get("title") or "").strip()
        for engine, page in completed.items()
    }
    non_empty_titles = {title for title in titles.values() if title}
    if len(non_empty_titles) > 1 or (non_empty_titles and any(not title for title in titles.values())):
        differences.append({"type": "title_difference", "severity": "strong", "values": titles})

    languages = {
        engine: str(page.get("language") or (page.get("dom_summary") or {}).get("document_language") or "").strip()
        for engine, page in completed.items()
    }
    non_empty_languages = {language.lower() for language in languages.values() if language}
    if len(non_empty_languages) > 1 or (non_empty_languages and any(not language for language in languages.values())):
        differences.append({"type": "language_difference", "severity": "strong", "values": languages})

    text_lengths = {
        engine: len(str(page.get("text_sample") or "").strip())
        for engine, page in completed.items()
    }
    if _major_numeric_difference(text_lengths, minimum_maximum=200):
        differences.append(
            {
                "type": "major_visible_text_difference",
                "severity": "strong",
                "values": text_lengths,
                "threshold": "minimum/maximum < 0.5 with maximum >= 200 bounded characters",
            }
        )

    dom_metrics: dict[str, dict[str, int]] = {}
    for metric in (
        "node_count",
        "heading_count",
        "link_count",
        "image_count",
        "form_count",
        "button_count",
        "focusable_count",
        "table_count",
        "iframe_count",
    ):
        values = {
            engine: int((page.get("dom_summary") or {}).get(metric) or 0)
            for engine, page in completed.items()
        }
        dom_metrics[metric] = values
        if _major_numeric_difference(values):
            differences.append(
                {
                    "type": "major_dom_count_difference",
                    "severity": "potential",
                    "metric": metric,
                    "values": values,
                    "threshold": "minimum/maximum < 0.5 with maximum >= 10",
                }
            )

    responsive_layouts = {
        engine: _named_layouts(page.get("responsive_snapshots"))
        for engine, page in completed.items()
    }
    responsive_names = sorted(
        set.intersection(
            *(set(layouts) for layouts in responsive_layouts.values())
        )
    ) if len(responsive_layouts) >= 2 else []
    for name in responsive_names:
        overflow = {
            engine: bool(layouts[name].get("horizontal_overflow"))
            for engine, layouts in responsive_layouts.items()
        }
        if len(set(overflow.values())) > 1:
            differences.append(
                {
                    "type": "responsive_overflow_difference",
                    "severity": "strong",
                    "viewport": name,
                    "values": overflow,
                }
            )

    scenario_layouts = {
        engine: _named_layouts(page.get("browser_scenarios"))
        for engine, page in completed.items()
    }
    scenario_names = sorted(
        set.intersection(
            *(set(layouts) for layouts in scenario_layouts.values())
        )
    ) if len(scenario_layouts) >= 2 else []
    for name in scenario_names:
        overflow = {
            engine: bool(layouts[name].get("horizontal_overflow"))
            for engine, layouts in scenario_layouts.items()
        }
        if len(set(overflow.values())) > 1:
            differences.append(
                {
                    "type": "scenario_overflow_difference",
                    "severity": "strong",
                    "scenario": name,
                    "values": overflow,
                }
            )
        scenario_text_lengths = {
            engine: int(layouts[name].get("visible_text_length") or 0)
            for engine, layouts in scenario_layouts.items()
        }
        if _major_numeric_difference(scenario_text_lengths, minimum_maximum=200):
            differences.append(
                {
                    "type": "major_scenario_text_difference",
                    "severity": "strong",
                    "scenario": name,
                    "values": scenario_text_lengths,
                    "threshold": "minimum/maximum < 0.5 with maximum >= 200 characters",
                }
            )

    regional_samples = {
        engine: {
            _regional_sample_key(sample): sample
            for sample in page.get("regional_text_evidence") or []
            if isinstance(sample, dict) and sample.get("text")
        }
        for engine, page in completed.items()
    }
    shared_regional_sample_keys = sorted(
        set.intersection(
            *(set(samples) for samples in regional_samples.values())
        )
    ) if len(regional_samples) >= 2 else []
    regional_font_families: dict[str, dict[str, str]] = {}
    for sample_key in shared_regional_sample_keys:
        sample_values = {
            engine: samples[sample_key]
            for engine, samples in regional_samples.items()
        }
        regional_font_families[sample_key] = {
            engine: str(sample.get("computed_font_family") or "")
            for engine, sample in sample_values.items()
        }
        clipped = {
            engine: bool(
                sample.get("clipped")
                or sample.get("horizontal_overflow")
                or sample.get("vertical_overflow")
            )
            for engine, sample in sample_values.items()
        }
        if len(set(clipped.values())) > 1:
            differences.append(
                {
                    "type": "regional_text_clipping_difference",
                    "severity": "strong",
                    "sample_key": sample_key,
                    "scripts": sample_values[next(iter(sample_values))].get("scripts") or [],
                    "values": clipped,
                }
            )
        line_counts = {
            engine: int(sample.get("line_count") or 0)
            for engine, sample in sample_values.items()
        }
        nonzero_line_counts = {count for count in line_counts.values() if count}
        if len(nonzero_line_counts) > 1:
            differences.append(
                {
                    "type": "regional_text_line_wrap_difference",
                    "severity": "potential",
                    "sample_key": sample_key,
                    "scripts": sample_values[next(iter(sample_values))].get("scripts") or [],
                    "values": line_counts,
                }
            )
        heights = {
            engine: float(sample.get("height") or 0)
            for engine, sample in sample_values.items()
        }
        positive_heights = [height for height in heights.values() if height > 0]
        if len(positive_heights) >= 2 and min(positive_heights) / max(positive_heights) < 0.75:
            differences.append(
                {
                    "type": "regional_text_height_difference",
                    "severity": "potential",
                    "sample_key": sample_key,
                    "scripts": sample_values[next(iter(sample_values))].get("scripts") or [],
                    "values": heights,
                    "threshold": "minimum/maximum height < 0.75",
                }
            )

    completed_engines = sorted(completed)
    attempted_engines = sorted(attempted)
    if differences:
        status = "potential_gap_observed"
        summary = (
            f"Cross-engine comparison for {page_url} observed {len(differences)} material difference(s) "
            f"across {len(attempted_engines)} attempted engine(s)."
        )
    elif len(completed_engines) >= 2:
        status = "evidence_collected"
        summary = (
            f"Cross-engine structural comparison for {page_url} found no material differences "
            f"across {len(completed_engines)} completed engine(s)."
        )
    else:
        status = "not_collected"
        summary = (
            f"Cross-engine comparison for {page_url} could not be completed; "
            f"{len(completed_engines)} of {len(attempted_engines)} attempted engine(s) completed."
        )
    return BrowserObservation(
        observation_id=f"BE-CROSS-ENGINE-{suffix}",
        category="cross_engine_comparison",
        page_url=page_url,
        status=status,
        summary=summary,
        related_gigw_clauses=["Q13"],
        confidence=0.9 if differences or len(completed_engines) >= 2 else 0.6,
        signals={
            "attempted_engines": attempted_engines,
            "completed_engines": completed_engines,
            "failed_engines": failed_engines,
            "difference_count": len(differences),
            "differences": differences,
            "compared_metrics": {
                "titles": titles,
                "languages": languages,
                "bounded_visible_text_lengths": text_lengths,
                "dom_counts": dom_metrics,
                "shared_responsive_viewports": responsive_names,
                "shared_scenarios": scenario_names,
                "regional_text_sample_counts": {
                    engine: len(samples)
                    for engine, samples in regional_samples.items()
                },
                "shared_regional_text_sample_count": len(shared_regional_sample_keys),
                "regional_text_computed_font_families": regional_font_families,
            },
        },
        limitation=(
            "This comparison detects material structural and overflow differences from bounded captures. "
            "It does not prove visual equivalence, regional-font correctness, browser-version coverage, "
            "operating-system consistency or complete interaction parity."
        ),
    )


def _cross_engine_observations(pages: list[dict[str, Any]]) -> list[BrowserObservation]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for page in pages:
        page_url = _normalized_page_url(page)
        if page_url:
            grouped.setdefault(page_url, []).append(page)
    observations: list[BrowserObservation] = []
    for index, (page_url, page_group) in enumerate(sorted(grouped.items()), start=1):
        known_engines = {_browser_engine(page) for page in page_group} - {"unknown"}
        if len(known_engines) < 2:
            continue
        observations.append(_cross_engine_observation(page_url, page_group, f"{index:03d}"))
    return observations


def _responsive_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    snapshots = list(page.get("responsive_snapshots") or [])
    overflow = [
        snapshot.get("name")
        for snapshot in snapshots
        if (snapshot.get("layout") or {}).get("horizontal_overflow")
    ]
    if not snapshots:
        status = "not_collected"
        summary = "No responsive viewport snapshots were collected."
    elif overflow:
        status = "potential_gap_observed"
        summary = f"Horizontal overflow was observed in {len(overflow)} responsive viewport(s)."
    else:
        status = "evidence_collected"
        summary = f"No horizontal overflow was observed in {len(snapshots)} responsive viewport(s)."
    return BrowserObservation(
        observation_id=f"BE-RESPONSIVE-{suffix}",
        category="responsive_layout",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["Q15", "A10", "A17", "L06"],
        confidence=0.9 if snapshots else 0.0,
        signals={"responsive_snapshots": snapshots, "overflow_viewports": overflow},
        limitation="Viewport screenshots and overflow metrics do not prove every responsive interaction or device behavior.",
    )


def _browser_engine_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    renderer = str((page.get("diagnostics") or {}).get("renderer") or "unknown")
    engine = renderer.removeprefix("playwright.")
    capture_status = str(page.get("status") or "unknown")
    completed = capture_status == "completed"
    return BrowserObservation(
        observation_id=f"BE-BROWSER-ENGINE-{suffix}",
        category="browser_engine_coverage",
        page_url=_page_url(page),
        status="evidence_collected" if completed else "not_collected",
        summary=(
            f"Rendered evidence was captured using browser engine '{engine}'."
            if completed
            else f"Browser engine '{engine}' capture ended with status '{capture_status}'."
        ),
        related_gigw_clauses=["Q13"],
        confidence=0.98 if completed and engine != "unknown" else 0.9 if engine != "unknown" else 0.4,
        signals={
            "renderer": renderer,
            "browser_engine": engine,
            "capture_status": capture_status,
            "error": page.get("error"),
        },
        limitation=(
            "A rendered capture from one engine does not establish testing or layout consistency "
            "across multiple browser engines, versions, operating systems or connection conditions."
        ),
    )


def _keyboard_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    trace = page.get("interaction_trace") or {}
    tab_sequence = list(trace.get("tab_sequence") or [])
    component_analysis = dict(trace.get("focus_component_analysis") or {})
    suspected_trap_count = int(component_analysis.get("suspected_focus_trap_count") or 0)
    focusable_count = int((page.get("dom_summary") or {}).get("focusable_count") or 0)
    unique_targets = int(trace.get("unique_focus_targets") or 0)
    if trace.get("status") != "completed":
        status = "not_collected"
        summary = "Keyboard interaction evidence was not completed."
    elif suspected_trap_count:
        status = "potential_gap_observed"
        summary = (
            f"Bounded keyboard traversal identified {suspected_trap_count} component-level "
            "focus-trap candidate(s)."
        )
    elif focusable_count and not tab_sequence:
        status = "potential_gap_observed"
        summary = "Focusable elements exist, but keyboard traversal did not expose a focus sequence."
    else:
        status = "evidence_collected"
        summary = f"Keyboard traversal recorded {len(tab_sequence)} steps across {unique_targets} unique focus targets."
    return BrowserObservation(
        observation_id=f"BE-KEYBOARD-{suffix}",
        category="keyboard_navigation",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A21", "A22", "A29", "A33", "A40", "A41"],
        confidence=0.85 if trace.get("status") == "completed" else 0.0,
        signals={
            "focusable_count": focusable_count,
            "tab_steps_requested": trace.get("tab_steps_requested"),
            "tab_sequence": tab_sequence,
            "unique_focus_targets": unique_targets,
            "focus_component_analysis": component_analysis,
            "suspected_focus_trap_count": suspected_trap_count,
        },
        limitation=(
            "A bounded Tab sequence can reveal focus behavior but cannot prove that every interactive function "
            "is keyboard operable, trap-free or visually focused. Component-level focus cycling is a review "
            "candidate until exact entry, exit and any documented non-standard exit method are verified."
        ),
    )


def _interaction_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    trace = page.get("interaction_trace") or {}
    candidates = list(trace.get("safe_interaction_candidates") or [])
    results = list(trace.get("safe_toggle_results") or [])
    failed = [result for result in results if result.get("status") == "failed"]
    activated = [result for result in results if result.get("status") == "activated"]
    if trace.get("status") != "completed":
        status = "not_collected"
        summary = "Safe scripted interaction evidence was not completed."
    elif failed:
        status = "potential_gap_observed"
        summary = f"{len(failed)} of {len(results)} allowlisted safe interaction(s) failed."
    else:
        status = "evidence_collected"
        summary = f"{len(activated)} allowlisted safe interaction(s) were activated without a recorded failure."
    return BrowserObservation(
        observation_id=f"BE-INTERACTION-{suffix}",
        category="safe_interactions",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A20", "A34", "A35", "A37", "A40", "A41"],
        confidence=0.75 if trace.get("status") == "completed" else 0.0,
        signals={
            "candidate_count": len(candidates),
            "activated_count": len(activated),
            "failed_count": len(failed),
            "results": results,
        },
        limitation=(
            "Only allowlisted, non-destructive controls are activated. Gesture, pointer-cancellation, motion "
            "and complex context-change behavior require clause-specific scripts."
        ),
    )


def _shortcut_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    dom_summary = page.get("dom_summary") or {}
    single_character_shortcut_count = int(dom_summary.get("single_character_shortcut_count") or 0)
    accesskey_count = int(dom_summary.get("accesskey_count") or 0)
    keydown_handler_attribute_count = int(dom_summary.get("keydown_handler_attribute_count") or 0)
    role_application_count = int(dom_summary.get("role_application_count") or 0)
    if single_character_shortcut_count:
        status = "potential_gap_observed"
        summary = (
            f"{single_character_shortcut_count} explicit single-character aria-keyshortcuts candidate(s) "
            "were observed in the rendered DOM."
        )
    elif accesskey_count or keydown_handler_attribute_count or role_application_count:
        status = "evidence_collected"
        summary = (
            "Rendered DOM exposed keyboard-shortcut review candidates: "
            f"{accesskey_count} accesskey attribute(s), {keydown_handler_attribute_count} inline key handler(s), "
            f"and {role_application_count} application role region(s)."
        )
    else:
        status = "not_applicable_observed"
        summary = "No explicit rendered keyboard-shortcut candidates were observed."
    return BrowserObservation(
        observation_id=f"BE-SHORTCUTS-{suffix}",
        category="keyboard_shortcuts",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A23"],
        confidence=0.82 if status == "potential_gap_observed" else 0.64,
        signals={
            "aria_keyshortcuts_count": int(dom_summary.get("aria_keyshortcuts_count") or 0),
            "single_character_shortcut_count": single_character_shortcut_count,
            "accesskey_count": accesskey_count,
            "keydown_handler_attribute_count": keydown_handler_attribute_count,
            "role_application_count": role_application_count,
        },
        limitation=(
            "Rendered DOM inventory can identify shortcut candidates, but proving turn-off/remap/focus-only "
            "behavior requires clause-specific interaction testing or developer evidence."
        ),
    )


def _time_limit_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    dom_summary = page.get("dom_summary") or {}
    timer_region_count = int(dom_summary.get("timer_region_count") or 0)
    meta_refresh_count = int(dom_summary.get("meta_refresh_count") or 0)
    countdown_text_candidate_count = int(dom_summary.get("countdown_text_candidate_count") or 0)
    progressbar_count = int(dom_summary.get("progressbar_count") or 0)
    if meta_refresh_count or timer_region_count or countdown_text_candidate_count:
        status = "potential_gap_observed"
        summary = (
            f"Rendered DOM exposed time-limit candidates: {meta_refresh_count} meta refresh tag(s), "
            f"{timer_region_count} timer region(s), and {countdown_text_candidate_count} countdown/session text signal(s)."
        )
    elif progressbar_count:
        status = "evidence_collected"
        summary = f"{progressbar_count} progressbar region(s) were observed; no timer/meta-refresh signal was captured."
    else:
        status = "not_applicable_observed"
        summary = "No rendered time-limit candidates were observed."
    return BrowserObservation(
        observation_id=f"BE-TIME-LIMITS-{suffix}",
        category="time_limits",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A24"],
        confidence=0.8 if status == "potential_gap_observed" else 0.62,
        signals={
            "timer_region_count": timer_region_count,
            "meta_refresh_count": meta_refresh_count,
            "countdown_text_candidate_count": countdown_text_candidate_count,
            "progressbar_count": progressbar_count,
        },
        limitation=(
            "A passive rendered snapshot can flag timer/session candidates, but proving extend/adjust/turn-off "
            "controls requires waiting through the workflow or authenticated/backend evidence."
        ),
    )


def _flashing_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    dom_summary = page.get("dom_summary") or {}
    rapid_animation_candidate_count = int(dom_summary.get("rapid_animation_candidate_count") or 0)
    css_animation_count = int(dom_summary.get("css_animation_count") or 0)
    animated_gif_count = int(dom_summary.get("animated_gif_count") or 0)
    marquee_region_count = int(dom_summary.get("marquee_region_count") or 0)
    if rapid_animation_candidate_count:
        status = "potential_gap_observed"
        summary = f"{rapid_animation_candidate_count} rapid CSS animation candidate(s) were observed in the rendered DOM."
    elif animated_gif_count or marquee_region_count:
        status = "evidence_collected"
        summary = (
            f"Rendered DOM exposed {animated_gif_count} animated GIF candidate(s) and "
            f"{marquee_region_count} marquee/moving region candidate(s) for flashing review."
        )
    else:
        status = "not_applicable_observed"
        summary = "No rendered flashing/rapid-animation candidates were observed."
    return BrowserObservation(
        observation_id=f"BE-FLASHING-{suffix}",
        category="flashing_content",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A26"],
        confidence=0.82 if status == "potential_gap_observed" else 0.62,
        signals={
            "rapid_animation_candidate_count": rapid_animation_candidate_count,
            "css_animation_count": css_animation_count,
            "animated_gif_count": animated_gif_count,
            "marquee_region_count": marquee_region_count,
        },
        limitation=(
            "Animation inventory can flag flashing candidates, but threshold confirmation requires frame/pixel "
            "sampling or specialist flashing-threshold analysis."
        ),
    )


def _media_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    media = list(page.get("media_elements") or [])
    autoplay_without_controls = [
        item
        for item in media
        if item.get("autoplay") and not item.get("muted") and not item.get("controls")
    ]
    moving_without_controls = [
        item
        for item in media
        if (item.get("autoplay") or item.get("loop")) and not item.get("controls")
    ]
    captioned = [
        item
        for item in media
        if any(str(track.get("kind") or "").lower() in {"captions", "subtitles"} for track in item.get("tracks") or [])
    ]
    if not media:
        status = "not_applicable_observed"
        summary = "No rendered audio or video elements were observed on this page."
    elif autoplay_without_controls:
        status = "potential_gap_observed"
        summary = f"{len(autoplay_without_controls)} audible autoplay media element(s) lacked visible controls."
    else:
        status = "evidence_collected"
        summary = f"{len(media)} media element(s) observed; {len(captioned)} exposed caption/subtitle tracks."
    return BrowserObservation(
        observation_id=f"BE-MEDIA-{suffix}",
        category="rendered_media",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A02", "A03", "A04", "A05", "A06", "A13", "A25"],
        confidence=0.85,
        signals={
            "media_count": len(media),
            "captioned_media_count": len(captioned),
            "audible_autoplay_without_controls_count": len(autoplay_without_controls),
            "moving_media_without_controls_count": len(moving_without_controls),
            "media": media,
        },
        limitation="DOM media attributes do not prove caption quality, flashing thresholds or every custom media player behavior.",
    )


def _live_region_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    dom_summary = page.get("dom_summary") or {}
    live_regions = [
        region
        for region in page.get("live_regions") or []
        if isinstance(region, dict)
    ]
    invalid_control_count = int(dom_summary.get("invalid_control_count") or 0)
    required_control_count = int(dom_summary.get("required_control_count") or 0)
    live_region_count = len(live_regions) or int(dom_summary.get("live_region_count") or 0)
    status_region_count = int(dom_summary.get("status_region_count") or 0)
    if invalid_control_count and not live_region_count:
        status = "potential_gap_observed"
        summary = (
            f"{invalid_control_count} invalid-control signal(s) were observed without a rendered "
            "ARIA live/status/message region."
        )
    elif live_region_count:
        status = "evidence_collected"
        summary = (
            f"{live_region_count} rendered live/status/message region(s) were captured; "
            f"{status_region_count} use status/alert/aria-live semantics."
        )
    else:
        status = "not_applicable_observed"
        summary = "No rendered live/status/message regions or invalid-control signals were observed."
    return BrowserObservation(
        observation_id=f"BE-LIVE-REGION-{suffix}",
        category="live_region_status",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["A50"],
        confidence=0.82 if status == "potential_gap_observed" else 0.72,
        signals={
            "live_region_count": live_region_count,
            "status_region_count": status_region_count,
            "required_control_count": required_control_count,
            "invalid_control_count": invalid_control_count,
            "live_regions": live_regions,
        },
        limitation=(
            "Live-region inventory can show whether status-message mechanisms exist, but it does not prove "
            "that every dynamic update is announced correctly by assistive technology."
        ),
    )


def _structure_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    headings = list(page.get("headings") or [])
    landmarks = list(page.get("landmarks") or [])
    forms = list(page.get("forms") or [])
    language = page.get("language") or (page.get("dom_summary") or {}).get("document_language")
    return BrowserObservation(
        observation_id=f"BE-STRUCTURE-{suffix}",
        category="rendered_structure",
        page_url=_page_url(page),
        status="evidence_collected",
        summary=(
            f"Rendered structure captured {len(headings)} heading(s), {len(landmarks)} landmark(s), "
            f"{len(forms)} form(s), language={language or 'not declared'}."
        ),
        related_gigw_clauses=["A07", "A32", "A38", "A45", "A49"],
        confidence=0.9,
        signals={
            "language": language,
            "headings": headings,
            "landmarks": landmarks,
            "forms": forms,
        },
        limitation="Structural evidence supports deterministic checks but does not establish semantic correctness by itself.",
    )


def _runtime_observation(page: dict[str, Any], suffix: str) -> BrowserObservation:
    performance = page.get("performance") or {}
    page_errors = list(page.get("page_errors") or [])
    console_errors = [
        message
        for message in page.get("console_messages") or []
        if str(message.get("type") or "").lower() == "error"
    ]
    if page_errors or console_errors:
        status = "potential_gap_observed"
        summary = f"{len(page_errors)} page error(s) and {len(console_errors)} console error(s) were observed."
    else:
        status = "evidence_collected"
        summary = "No page or console errors were observed during the bounded rendered capture."
    return BrowserObservation(
        observation_id=f"BE-RUNTIME-{suffix}",
        category="runtime_and_performance",
        page_url=_page_url(page),
        status=status,
        summary=summary,
        related_gigw_clauses=["L04", "L06"],
        confidence=0.75,
        signals={
            "performance": performance,
            "page_errors": page_errors,
            "console_errors": console_errors,
        },
        limitation="A single bounded browser session is not an uptime, load, scalability or cross-browser test.",
    )


def _scenario_observations(page: dict[str, Any], suffix: str) -> list[BrowserObservation]:
    observations: list[BrowserObservation] = []
    for scenario in page.get("browser_scenarios") or []:
        if not isinstance(scenario, dict):
            continue
        name = str(scenario.get("name") or "unknown")
        if name == "scenario_capture_error":
            observations.append(
                BrowserObservation(
                    observation_id=f"BE-SCENARIO-ERROR-{suffix}",
                    category="browser_scenario_error",
                    page_url=_page_url(page),
                    status="not_collected",
                    summary=f"Browser scenario capture failed: {scenario.get('error')}",
                    related_gigw_clauses=scenario.get("related_gigw_clauses") or [],
                    confidence=0.0,
                    signals=scenario,
                    limitation="Scenario evidence is unavailable for this page.",
                )
            )
            continue
        layout = scenario.get("layout") or {}
        horizontal_overflow = bool(layout.get("horizontal_overflow"))
        status = "potential_gap_observed" if horizontal_overflow else "evidence_collected"
        observations.append(
            BrowserObservation(
                observation_id=f"BE-SCENARIO-{name.upper().replace('-', '_')}-{suffix}",
                category=f"browser_scenario:{name}",
                page_url=_page_url(page),
                status=status,
                summary=(
                    f"Scenario '{name}' captured with horizontal_overflow={horizontal_overflow}, "
                    f"visible_text_length={layout.get('visible_text_length')}."
                ),
                related_gigw_clauses=scenario.get("related_gigw_clauses") or [],
                confidence=0.75,
                signals=scenario,
                limitation=scenario.get("scenario_note")
                or "Scenario evidence is bounded and does not replace full manual/device testing.",
            )
        )
    return observations


def build_clause_targeted_browser_evidence(rendered_pages: list[dict[str, Any]] | None) -> dict[str, Any]:
    attempted_pages = [
        page
        for page in (rendered_pages or [])
        if isinstance(page, dict)
    ]
    pages = [
        page
        for page in attempted_pages
        if page.get("status") == "completed"
    ]
    observations: list[dict[str, Any]] = [
        _browser_engine_observation(page, f"{index:03d}").to_dict()
        for index, page in enumerate(attempted_pages, start=1)
    ]
    observations.extend(
        observation.to_dict()
        for observation in _cross_engine_observations(attempted_pages)
    )
    for index, page in enumerate(pages, start=1):
        suffix = f"{index:03d}"
        page_observations = [
            _responsive_observation(page, suffix),
            _regional_text_observation(page, suffix),
            _keyboard_observation(page, suffix),
            _interaction_observation(page, suffix),
            _shortcut_observation(page, suffix),
            _time_limit_observation(page, suffix),
            _flashing_observation(page, suffix),
            _media_observation(page, suffix),
            _live_region_observation(page, suffix),
            _structure_observation(page, suffix),
            _runtime_observation(page, suffix),
            *_scenario_observations(page, suffix),
        ]
        observations.extend(observation.to_dict() for observation in page_observations)

    status_counts = Counter(str(observation.get("status")) for observation in observations)
    clause_ids = sorted(
        {
            clause_id
            for observation in observations
            for clause_id in observation.get("related_gigw_clauses") or []
        }
    )
    unique_completed_page_urls = {
        page_url
        for page in pages
        for page_url in [_normalized_page_url(page)]
        if page_url
    }
    return {
        "schema_version": "1.0",
        "generated_at": _now_iso(),
        "status": "collected" if observations else "not_available",
        "observations": observations,
        "summary": {
            "attempted_render_count": len(attempted_pages),
            "rendered_page_count": len(pages),
            "completed_render_count": len(pages),
            "unique_rendered_page_count": len(unique_completed_page_urls),
            "cross_engine_comparison_count": sum(
                1
                for observation in observations
                if observation.get("category") == "cross_engine_comparison"
            ),
            "observation_count": len(observations),
            "status_counts": dict(status_counts),
            "related_clause_count": len(clause_ids),
            "related_clause_ids": clause_ids,
            "evidence_note": (
                "Clause-targeted browser observations are evidence inputs, not compliance judgements. "
                "Final findings require clause-specific deterministic logic, external tools or grounded AI review."
            ),
        },
    }
