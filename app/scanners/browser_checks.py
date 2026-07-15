from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.knowledge.clauses_loader import get_clause_catalog
from app.scanners.base import Finding


BROWSER_CHECK_CLAUSES = (
    "Q13",
    "Q15",
    "Q16",
    "Q20",
    "A02",
    "A03",
    "A04",
    "A05",
    "A06",
    "A10",
    "A13",
    "A15",
    "A17",
    "A19",
    "A20",
    "A21",
    "A22",
    "A23",
    "A24",
    "A25",
    "A26",
    "A29",
    "A32",
    "A33",
    "A34",
    "A35",
    "A37",
    "A40",
    "A41",
    "A38",
    "A39",
    "A50",
)


def _observations_by_category(browser_evidence: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    summary = (browser_evidence or {}).get("summary") or {}
    if isinstance(summary, dict):
        grouped["__summary__"].append(summary)
    for observation in (browser_evidence or {}).get("observations") or []:
        if isinstance(observation, dict):
            grouped[str(observation.get("category") or "unknown")].append(observation)
    return grouped


def _complete_rendered_public_scope(grouped: dict[str, list[dict[str, Any]]]) -> bool:
    summary = (grouped.get("__summary__") or [{}])[0]
    return bool(
        summary.get("crawl_scope_exhausted")
        and summary.get("all_completed_crawl_pages_rendered")
    )


def _completed_crawl_page_count(grouped: dict[str, list[dict[str, Any]]]) -> int:
    summary = (grouped.get("__summary__") or [{}])[0]
    try:
        return int(summary.get("completed_crawl_page_count") or 0)
    except (TypeError, ValueError):
        return 0


def _has_narrow_reflow_viewport(observations: list[dict[str, Any]]) -> bool:
    for observation in observations:
        for snapshot in (observation.get("signals") or {}).get("responsive_snapshots") or []:
            if not isinstance(snapshot, dict):
                continue
            viewport = snapshot.get("viewport") or {}
            try:
                if int(viewport.get("width") or 0) <= 320:
                    return True
            except (TypeError, ValueError):
                continue
    return False


def _locations(observations: list[dict[str, Any]], category: str) -> list[dict[str, Any]]:
    return [
        {
            "page_url": observation.get("page_url"),
            "evidence_type": "browser_check_target",
            "signal": category,
            "value": observation.get("status"),
            "source": "browser_clause_evidence",
            "metadata": {
                "observation_id": observation.get("observation_id"),
                "summary": observation.get("summary"),
                "limitation": observation.get("limitation"),
            },
        }
        for observation in observations
    ]


def _finding(
    clause_id: str,
    status: str,
    evidence: str,
    fix: str,
    observations: list[dict[str, Any]],
    category: str,
    confidence: float,
    manual_review_reason: str | None,
    metadata: dict[str, Any] | None = None,
) -> Finding:
    clause = get_clause_catalog().require(clause_id)
    return Finding(
        clause_id=clause_id,
        domain=clause.domain.value,
        title=clause.title,
        status=status,
        severity=clause.severity.value,
        evidence=evidence,
        fix=fix,
        automatable=True,
        reference=clause.gigw_reference,
        method="browser_automation",
        automation_level="automated",
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        evidence_locations=_locations(observations, category),
        metadata={
            "current_evidence_depth": "clause_targeted_browser_observation",
            "observation_category": category,
            "observation_count": len(observations),
            **(metadata or {}),
        },
    )


def _not_checked_finding(clause_id: str, category: str) -> Finding:
    return _finding(
        clause_id,
        "manual",
        "No completed clause-targeted browser observations were available for this check.",
        "Run the complete audit with rendered browser evidence enabled, then review the resulting clause-targeted observations.",
        [],
        category,
        0.2,
        "Rendered browser evidence was unavailable, so this clause cannot be judged.",
        {"current_evidence_depth": "browser_evidence_unavailable"},
    )


def _cross_browser_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    engine_observations = grouped.get("browser_engine_coverage") or []
    comparison_observations = grouped.get("cross_engine_comparison") or []
    regional_observations = grouped.get("regional_text_rendering") or []
    observations = [*engine_observations, *comparison_observations, *regional_observations]
    if not engine_observations:
        return _not_checked_finding("Q13", "browser_engine_coverage")
    attempted_engines = sorted(
        {
            str((observation.get("signals") or {}).get("browser_engine") or "unknown")
            for observation in engine_observations
        }
    )
    completed_engines = sorted(
        {
            str((observation.get("signals") or {}).get("browser_engine") or "unknown")
            for observation in engine_observations
            if observation.get("status") == "evidence_collected"
        }
    )
    known_completed_engines = [engine for engine in completed_engines if engine != "unknown"]
    unavailable_engines = sorted(set(attempted_engines) - set(completed_engines))
    compared_pages = [
        observation
        for observation in comparison_observations
        if observation.get("status") in {"evidence_collected", "potential_gap_observed"}
    ]
    structurally_compared_pages = [
        observation
        for observation in comparison_observations
        if len((observation.get("signals") or {}).get("completed_engines") or []) >= 2
    ]
    comparison_gaps = [
        observation
        for observation in comparison_observations
        if observation.get("status") == "potential_gap_observed"
    ]
    material_difference_count = sum(
        int((observation.get("signals") or {}).get("difference_count") or 0)
        for observation in comparison_gaps
    )
    regional_sample_count = sum(
        int((observation.get("signals") or {}).get("sample_count") or 0)
        for observation in regional_observations
    )
    regional_gap_sample_count = sum(
        int((observation.get("signals") or {}).get("potential_gap_sample_count") or 0)
        for observation in regional_observations
    )
    complete_scope = _complete_rendered_public_scope(grouped)
    completed_crawl_page_count = _completed_crawl_page_count(grouped)
    complete_comparison_scope = bool(
        complete_scope
        and completed_crawl_page_count > 0
        and len(structurally_compared_pages) >= completed_crawl_page_count
        and len(known_completed_engines) >= 2
        and not unavailable_engines
    )
    clean_complete_comparison = bool(
        complete_comparison_scope
        and not comparison_gaps
        and material_difference_count == 0
        and regional_gap_sample_count == 0
    )
    if len(known_completed_engines) < 2:
        evidence = (
            f"Rendered evidence was captured from {len(engine_observations)} page-engine attempt(s) using "
            f"{', '.join(known_completed_engines) if known_completed_engines else 'no completed browser engine'}. "
            "Multi-browser testing has not yet been performed."
        )
        confidence = 0.98 if known_completed_engines else 0.5
    elif comparison_gaps and material_difference_count > 0:
        evidence = (
            f"Rendered compatibility evidence exposed {material_difference_count} cross-engine material "
            f"difference(s) on {len(comparison_gaps)} page(s), across completed engines "
            f"{', '.join(known_completed_engines)}. "
            f"Rendered captures included {regional_sample_count} Hindi/regional-language text sample(s), with "
            f"{regional_gap_sample_count} per-engine potential gap signal(s). "
            "These are traceable compatibility failures in the tested browser-engine sample."
        )
        confidence = 0.88
    elif regional_gap_sample_count:
        evidence = (
            f"Rendered captures included {regional_sample_count} Hindi/regional-language text sample(s), with "
            f"{regional_gap_sample_count} per-engine potential gap signal(s), across completed engines "
            f"{', '.join(known_completed_engines)}. No material same-URL cross-engine DOM/layout difference "
            "was confirmed."
        )
        confidence = 0.82
    elif compared_pages:
        evidence = (
            f"Cross-engine structural comparison found no material differences on {len(compared_pages)} page(s) "
            f"across completed engines {', '.join(known_completed_engines)}. "
            f"Rendered captures included {regional_sample_count} Hindi/regional-language text sample(s). "
            + (
                "The complete rendered crawl scope was compared without material differences."
                if clean_complete_comparison
                else "Visual equivalence and broader environment coverage remain pending."
            )
        )
        confidence = 0.9 if clean_complete_comparison else 0.86
    else:
        evidence = (
            f"Rendered evidence includes {len(known_completed_engines)} completed browser engines "
            f"({', '.join(known_completed_engines)}) across {len(engine_observations)} page-engine attempt(s), "
            "but no same-URL cross-engine comparison could be completed."
        )
        confidence = 0.84
    return _finding(
        "Q13",
        "fail"
        if comparison_gaps and material_difference_count > 0
        else "pass"
        if clean_complete_comparison
        else "partial",
        evidence,
        "Review potential cross-engine differences, then verify Hindi/regional-font layout and representative interactions across the target browser and operating-system matrix.",
        observations,
        "cross_engine_comparison",
        confidence,
        None
        if (comparison_gaps and material_difference_count > 0) or clean_complete_comparison
        else (
            "Structural comparison can expose material differences, but it does not prove visual equivalence "
            "or Hindi/regional-font consistency."
        ),
        {
            "attempted_browser_engines": attempted_engines,
            "observed_browser_engines": completed_engines,
            "unavailable_browser_engines": unavailable_engines,
            "known_browser_engine_count": len(known_completed_engines),
            "cross_engine_comparison_count": len(comparison_observations),
            "cross_engine_compared_page_count": len(compared_pages),
            "cross_engine_structurally_compared_page_count": len(structurally_compared_pages),
            "cross_engine_potential_gap_page_count": len(comparison_gaps),
            "cross_engine_material_difference_count": material_difference_count,
            "cross_engine_layout_diff_completed": bool(structurally_compared_pages),
            "complete_rendered_public_scope": complete_scope,
            "complete_cross_engine_comparison_scope": complete_comparison_scope,
            "regional_text_sample_count": regional_sample_count,
            "regional_text_potential_gap_sample_count": regional_gap_sample_count,
            "regional_text_evidence_collected": regional_sample_count > 0,
        },
    )


def _responsive_findings(grouped: dict[str, list[dict[str, Any]]]) -> list[Finding]:
    observations = grouped.get("responsive_layout") or []
    if not observations:
        return [
            _not_checked_finding("A10", "responsive_layout"),
            _not_checked_finding("Q15", "responsive_layout"),
            _not_checked_finding("A17", "responsive_layout"),
        ]
    overflow_observations = [
        observation
        for observation in observations
        if (observation.get("signals") or {}).get("overflow_viewports")
    ]
    if overflow_observations:
        overflow_pages = [observation.get("page_url") for observation in overflow_observations]
        responsive_evidence = (
            f"Horizontal overflow was observed on {len(overflow_observations)} rendered page(s): "
            f"{', '.join(str(page) for page in overflow_pages[:5])}. "
            "This is a concrete responsive-layout gap on the tested viewports, but exception content "
            "and the exact 320 CSS pixel reflow condition still require clause-specific review."
        )
        responsive_reason = (
            "Potential responsive/reflow gaps were observed. Confirm whether any overflowing content "
            "qualifies for a two-dimensional-layout exception and test the exact required viewport."
        )
        return [
            _finding(
                "A10",
                "partial",
                responsive_evidence,
                "Ensure content does not lock users into a single display orientation unless essential.",
                overflow_observations,
                "responsive_layout",
                0.7,
                "Responsive overflow was observed. Exact orientation-lock behavior still requires browser/device verification.",
                {
                    "overflow_page_count": len(overflow_observations),
                    "orientation_specific_test_pending": True,
                },
            ),
            _finding(
                "Q15",
                "fail",
                responsive_evidence,
                "Remove avoidable horizontal overflow and verify responsive layouts across the required device and browser matrix.",
                overflow_observations,
                "responsive_layout",
                0.88,
                None,
                {"overflow_page_count": len(overflow_observations)},
            ),
            _finding(
                "A17",
                "fail",
                responsive_evidence,
                "Ensure content reflows without loss of information or avoidable two-dimensional scrolling at the specified WCAG dimensions.",
                overflow_observations,
                "responsive_layout",
                0.82,
                None,
                {"overflow_page_count": len(overflow_observations), "exact_320px_test_pending": True},
            ),
        ]

    evidence = (
        f"No horizontal overflow was observed across {len(observations)} rendered page(s) at the configured "
        "mobile/tablet viewports. This is positive sampled evidence, not proof across the complete site, "
        "all devices, or the exact 320 CSS pixel reflow condition."
    )
    complete_scope = _complete_rendered_public_scope(grouped)
    has_narrow_reflow = _has_narrow_reflow_viewport(observations)
    a17_final_pass = complete_scope and has_narrow_reflow
    return [
        _finding(
            "A10",
            "partial",
            evidence + " This is supporting evidence for orientation flexibility, not a direct orientation-lock test.",
            "Run explicit portrait and landscape orientation checks on representative device classes.",
            observations,
            "responsive_layout",
            0.68,
            "Configured responsive viewport evidence cannot prove the site does not restrict orientation.",
            {
                "orientation_specific_test_pending": True,
                "responsive_observation_count": len(observations),
            },
        ),
        _finding(
            "Q15",
            "pass" if complete_scope else "partial",
            (
                f"No horizontal overflow was observed across all {len(observations)} rendered completed crawl page(s)."
                if complete_scope
                else evidence
            ),
            "Continue testing responsive layouts across the complete page inventory and target device/browser matrix.",
            observations,
            "responsive_layout",
            0.86 if complete_scope else 0.8,
            None
            if complete_scope
            else "Rendered samples passed the configured viewports; complete-site and broader device/browser verification remains pending.",
            {"complete_rendered_public_scope": complete_scope},
        ),
        _finding(
            "A17",
            "pass" if a17_final_pass else "partial",
            (
                f"No horizontal overflow was observed across all {len(observations)} rendered completed crawl page(s) "
                "including a 320 CSS pixel responsive viewport."
                if a17_final_pass
                else evidence
            ),
            "Run the exact 320 CSS pixel and zoom/reflow tests across representative page types and exception content.",
            observations,
            "responsive_layout",
            0.86 if a17_final_pass else 0.78,
            None
            if a17_final_pass
            else "The exact WCAG reflow dimensions and complete-site coverage remain pending.",
            {
                "exact_320px_test_pending": not has_narrow_reflow,
                "complete_rendered_public_scope": complete_scope,
                "narrow_reflow_viewport_observed": has_narrow_reflow,
            },
        ),
    ]


def _autoplay_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("rendered_media") or []
    if not observations:
        return _not_checked_finding("A13", "rendered_media")
    risky = [
        observation
        for observation in observations
        if int((observation.get("signals") or {}).get("audible_autoplay_without_controls_count") or 0) > 0
    ]
    if risky:
        count = sum(
            int((observation.get("signals") or {}).get("audible_autoplay_without_controls_count") or 0)
            for observation in risky
        )
        return _finding(
            "A13",
            "fail",
            f"{count} rendered media element(s) were observed with audible autoplay and no native controls. "
            "No native pause, stop, mute or volume control was exposed in the rendered DOM evidence.",
            "Prevent audible autoplay beyond three seconds or provide an independently operable pause, stop, or volume mechanism.",
            risky,
            "rendered_media",
            0.82,
            None,
            {"audible_autoplay_without_controls_count": count},
        )
    return _finding(
        "A13",
        "pass",
        f"No audible autoplay-without-controls signal was observed across {len(observations)} rendered page(s). "
        "Within the rendered browser evidence scope, no uncontrolled audible autoplay was detected.",
        "Continue testing all media players, including custom controls and audio that starts after interaction.",
        observations,
        "rendered_media",
        0.75,
        None,
    )


def _moving_content_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("rendered_media") or []
    if not observations:
        return _not_checked_finding("A25", "rendered_media")
    media = _media_items(observations)
    moving_without_controls = [
        item
        for item in media
        if (item.get("autoplay") or item.get("loop")) and not item.get("controls")
    ]
    moving_candidates = [
        item
        for item in media
        if item.get("autoplay") or item.get("loop")
    ]
    if moving_without_controls:
        return _media_clause_finding(
            "A25",
            observations,
            "fail",
            f"{len(moving_without_controls)} rendered moving/auto-playing media candidate(s) lacked native controls. "
            "The rendered DOM did not expose native pause/stop/hide controls for these media element(s).",
            "Provide user-operable pause, stop, hide or control mechanisms for moving, blinking, scrolling or auto-updating content.",
            moving_without_controls,
            confidence=0.78,
            manual_review_reason=None,
            metadata={
                "moving_media_candidate_count": len(moving_candidates),
                "moving_media_without_controls_count": len(moving_without_controls),
            },
        )
    return _media_clause_finding(
        "A25",
        observations,
        "pass",
        f"{len(moving_candidates)} rendered autoplay/loop media candidate(s) were observed across "
        f"{len(observations)} page observation(s), with no missing native-control signal in the rendered DOM.",
        "Continue checking custom carousels, marquees, animations and auto-updating components with rendered interaction and VLM review.",
        moving_candidates or media,
        confidence=0.66,
        manual_review_reason=None,
        metadata={
            "moving_media_candidate_count": len(moving_candidates),
            "moving_media_without_controls_count": 0,
            "non_media_motion_evidence_pending": True,
        },
    )


def _character_shortcut_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("keyboard_shortcuts") or []
    if not observations:
        return _not_checked_finding("A23", "keyboard_shortcuts")
    explicit_shortcut_observations = [
        observation
        for observation in observations
        if int((observation.get("signals") or {}).get("single_character_shortcut_count") or 0) > 0
    ]
    review_candidate_count = sum(
        int((observation.get("signals") or {}).get("accesskey_count") or 0)
        + int((observation.get("signals") or {}).get("keydown_handler_attribute_count") or 0)
        + int((observation.get("signals") or {}).get("role_application_count") or 0)
        for observation in observations
    )
    explicit_count = sum(
        int((observation.get("signals") or {}).get("single_character_shortcut_count") or 0)
        for observation in observations
    )
    if explicit_shortcut_observations:
        return _finding(
            "A23",
            "partial",
            (
                f"Rendered DOM exposed {explicit_count} explicit single-character keyboard shortcut "
                f"candidate(s) on {len(explicit_shortcut_observations)} page observation(s)."
            ),
            "Verify each single-character shortcut can be turned off, remapped, or is active only when the related component has focus.",
            explicit_shortcut_observations,
            "keyboard_shortcuts",
            0.82,
            "Shortcut candidates were observed, but turn-off/remap/focus-only behavior requires interaction or developer evidence.",
            {
                "single_character_shortcut_count": explicit_count,
                "keyboard_shortcut_review_candidate_count": review_candidate_count,
            },
        )
    return _finding(
        "A23",
        "partial",
        (
            f"Rendered shortcut inventory found no explicit single-character aria-keyshortcuts across "
            f"{len(observations)} page observation(s). It recorded {review_candidate_count} broader "
            "keyboard-shortcut review candidate signal(s)."
        ),
        "Review custom keyboard handling and application widgets for single-character shortcuts before final acceptance.",
        observations,
        "keyboard_shortcuts",
        0.62,
        "Absence of explicit DOM shortcut markers does not prove scripts do not implement character-key shortcuts.",
        {
            "single_character_shortcut_count": 0,
            "keyboard_shortcut_review_candidate_count": review_candidate_count,
        },
    )


def _time_limit_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("time_limits") or []
    if not observations:
        return _not_checked_finding("A24", "time_limits")
    time_limit_observations = [
        observation
        for observation in observations
        if int((observation.get("signals") or {}).get("meta_refresh_count") or 0) > 0
        or int((observation.get("signals") or {}).get("timer_region_count") or 0) > 0
        or int((observation.get("signals") or {}).get("countdown_text_candidate_count") or 0) > 0
    ]
    meta_refresh_count = sum(int((observation.get("signals") or {}).get("meta_refresh_count") or 0) for observation in observations)
    timer_region_count = sum(int((observation.get("signals") or {}).get("timer_region_count") or 0) for observation in observations)
    countdown_text_candidate_count = sum(
        int((observation.get("signals") or {}).get("countdown_text_candidate_count") or 0)
        for observation in observations
    )
    if time_limit_observations:
        return _finding(
            "A24",
            "partial",
            (
                f"Rendered evidence found time-limit candidates on {len(time_limit_observations)} page observation(s): "
                f"{meta_refresh_count} meta refresh tag(s), {timer_region_count} timer region(s), and "
                f"{countdown_text_candidate_count} countdown/session text signal(s)."
            ),
            "Verify each time limit can be turned off, adjusted, extended, or qualifies under an allowed exception.",
            time_limit_observations,
            "time_limits",
            0.8,
            "Timer candidates were observed, but extension/adjustment controls require workflow timing or backend evidence.",
            {
                "meta_refresh_count": meta_refresh_count,
                "timer_region_count": timer_region_count,
                "countdown_text_candidate_count": countdown_text_candidate_count,
            },
        )
    return _finding(
        "A24",
        "pass",
        f"No rendered timer, meta-refresh or countdown/session text candidates were observed across {len(observations)} page observation(s).",
        "Exercise authenticated and transactional workflows to verify no hidden session, OTP, captcha or form-submission time limits violate the clause.",
        observations,
        "time_limits",
        0.62,
        None,
        {
            "meta_refresh_count": 0,
            "timer_region_count": 0,
            "countdown_text_candidate_count": 0,
        },
    )


def _flashing_content_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("flashing_content") or []
    if not observations:
        return _not_checked_finding("A26", "flashing_content")
    rapid_observations = [
        observation
        for observation in observations
        if int((observation.get("signals") or {}).get("rapid_animation_candidate_count") or 0) > 0
    ]
    rapid_count = sum(
        int((observation.get("signals") or {}).get("rapid_animation_candidate_count") or 0)
        for observation in observations
    )
    animated_gif_count = sum(int((observation.get("signals") or {}).get("animated_gif_count") or 0) for observation in observations)
    marquee_region_count = sum(int((observation.get("signals") or {}).get("marquee_region_count") or 0) for observation in observations)
    css_animation_count = sum(int((observation.get("signals") or {}).get("css_animation_count") or 0) for observation in observations)
    if rapid_observations:
        return _finding(
            "A26",
            "partial",
            (
                f"Rendered DOM exposed {rapid_count} rapid CSS animation candidate(s) on "
                f"{len(rapid_observations)} page observation(s)."
            ),
            "Run flashing-threshold analysis on the affected rendered regions and remove or slow any flashing above the allowed threshold.",
            rapid_observations,
            "flashing_content",
            0.82,
            "Rapid animation candidates were observed, but exact flash frequency, area and red-flash thresholds require frame/pixel analysis.",
            {
                "rapid_animation_candidate_count": rapid_count,
                "css_animation_count": css_animation_count,
                "animated_gif_count": animated_gif_count,
                "marquee_region_count": marquee_region_count,
                "frame_pixel_threshold_analysis_completed": False,
            },
        )
    return _finding(
        "A26",
        "pass",
        (
            f"Rendered flashing inventory found no rapid CSS animation candidates across {len(observations)} page observation(s). "
            f"It recorded {css_animation_count} CSS animation(s), {animated_gif_count} animated GIF candidate(s), "
            f"and {marquee_region_count} marquee/moving region candidate(s)."
        ),
        "Review any animated GIF, carousel, marquee or scripted animation with frame-based flashing analysis before final acceptance.",
        observations,
        "flashing_content",
        0.62,
        None,
        {
            "rapid_animation_candidate_count": 0,
            "css_animation_count": css_animation_count,
            "animated_gif_count": animated_gif_count,
            "marquee_region_count": marquee_region_count,
            "frame_pixel_threshold_analysis_completed": False,
        },
    )


def _media_items(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for observation in observations:
        for item in (observation.get("signals") or {}).get("media") or []:
            if isinstance(item, dict):
                items.append({**item, "_page_url": observation.get("page_url")})
    return items


def _has_caption_track(item: dict[str, Any]) -> bool:
    return any(
        str(track.get("kind") or "").lower() in {"captions", "subtitles"}
        for track in item.get("tracks") or []
        if isinstance(track, dict)
    )


def _has_description_track(item: dict[str, Any]) -> bool:
    return any(
        str(track.get("kind") or "").lower() in {"descriptions", "description"}
        for track in item.get("tracks") or []
        if isinstance(track, dict)
    )


def _has_transcript(item: dict[str, Any]) -> bool:
    return bool(item.get("has_transcript_link_nearby"))


def _media_locations(items: list[dict[str, Any]], signal: str) -> list[dict[str, Any]]:
    return [
        {
            "page_url": item.get("_page_url"),
            "evidence_type": "rendered_media",
            "signal": signal,
            "value": item.get("tag"),
            "source": "browser_clause_evidence",
            "metadata": {
                "src": item.get("src"),
                "sources": item.get("sources") or [],
                "tracks": item.get("tracks") or [],
                "has_captions": _has_caption_track(item),
                "has_description_track": _has_description_track(item),
                "has_transcript_link_nearby": _has_transcript(item),
                "context": item.get("context"),
            },
        }
        for item in items
    ]


def _media_clause_finding(
    clause_id: str,
    observations: list[dict[str, Any]],
    status: str,
    evidence: str,
    fix: str,
    items: list[dict[str, Any]],
    *,
    confidence: float,
    manual_review_reason: str | None,
    metadata: dict[str, Any] | None = None,
) -> Finding:
    clause = get_clause_catalog().require(clause_id)
    return Finding(
        clause_id=clause_id,
        domain=clause.domain.value,
        title=clause.title,
        status=status,
        severity=clause.severity.value,
        evidence=evidence,
        fix=fix,
        automatable=True,
        reference=clause.gigw_reference,
        confidence=confidence,
        manual_review_reason=manual_review_reason,
        evidence_locations=_media_locations(items, "rendered_media")
        if items
        else _locations(observations, "rendered_media"),
        metadata={
            "current_evidence_depth": "rendered_media_dom_and_track_inventory",
            "observation_category": "rendered_media",
            "observation_count": len(observations),
            "media_item_count": len(items),
            **(metadata or {}),
        },
    )


def _media_accessibility_findings(grouped: dict[str, list[dict[str, Any]]]) -> list[Finding]:
    observations = grouped.get("rendered_media") or []
    if not observations:
        return [
            _not_checked_finding("A02", "rendered_media"),
            _not_checked_finding("A03", "rendered_media"),
            _not_checked_finding("A04", "rendered_media"),
            _not_checked_finding("A05", "rendered_media"),
            _not_checked_finding("A06", "rendered_media"),
        ]

    media = _media_items(observations)
    audio_items = [item for item in media if item.get("tag") == "audio"]
    video_items = [item for item in media if item.get("tag") == "video"]
    media_without_transcript = [item for item in media if not _has_transcript(item)]
    video_without_captions = [item for item in video_items if not _has_caption_track(item)]
    video_without_description = [
        item
        for item in video_items
        if not _has_description_track(item) and not _has_transcript(item)
    ]
    live_candidates = [
        item
        for item in media
        if "live" in str(item.get("context") or "").lower()
        or "stream" in str(item.get("context") or "").lower()
        or "webcast" in str(item.get("context") or "").lower()
    ]
    live_without_captions = [
        item
        for item in live_candidates
        if item.get("tag") == "video" and not _has_caption_track(item)
    ]

    if not media:
        no_media_evidence = (
            "No rendered audio or video elements were observed in the sampled rendered pages. "
            "The media clause is not applicable within the rendered audit scope."
        )
        return [
            _media_clause_finding(
                clause_id,
                observations,
                "not_applicable",
                no_media_evidence,
                "Continue checking media-heavy pages, embedded players and downloadable media.",
                [],
                confidence=0.7,
                manual_review_reason=None,
                metadata={"observed_media_absent": True},
            )
            for clause_id in ("A02", "A03", "A04", "A05", "A06")
        ]

    a02_status = "partial"
    a02_evidence = (
        f"{len(media_without_transcript)} of {len(media)} rendered audio/video element(s) lacked a nearby "
        "transcript or equivalent alternative signal."
        if media_without_transcript
        else f"All {len(media)} rendered audio/video element(s) exposed a nearby transcript/equivalent signal."
    )
    a03_evidence = (
        f"{len(video_without_captions)} of {len(video_items)} rendered video element(s) lacked captions/subtitle track evidence."
        if video_items
        else "No rendered video elements were observed in the sampled pages."
    )
    a04_evidence = (
        f"{len(video_without_description)} of {len(video_items)} rendered video element(s) lacked audio-description "
        "track or nearby transcript evidence."
        if video_items
        else "No rendered synchronised video elements were observed in the sampled pages."
    )
    a05_evidence = (
        f"{len(live_without_captions)} live-media candidate video element(s) lacked captions/subtitle track evidence."
        if live_candidates
        else "No live-media candidate text was observed near rendered media elements in the sampled pages."
    )
    a06_evidence = (
        f"{len(video_without_description)} of {len(video_items)} rendered video element(s) lacked audio-description "
        "track or transcript fallback evidence."
        if video_items
        else "No rendered video elements were observed in the sampled pages."
    )

    return [
        _media_clause_finding(
            "A02",
            observations,
            "fail" if media_without_transcript else a02_status,
            a02_evidence,
            "Provide text transcripts or equivalent alternatives for prerecorded audio-only and video-only media.",
            media_without_transcript or media,
            confidence=0.78 if media_without_transcript else 0.72,
            manual_review_reason=None if media_without_transcript else (
                "DOM evidence can detect transcript signals, but media type, prerecorded status and equivalence "
                "of the alternative require review."
            ),
            metadata={
                "audio_item_count": len(audio_items),
                "video_item_count": len(video_items),
                "media_without_transcript_count": len(media_without_transcript),
            },
        ),
        _media_clause_finding(
            "A03",
            observations,
            "fail" if video_without_captions else "partial",
            a03_evidence,
            "Provide synchronized captions for prerecorded video/audio media where required.",
            video_without_captions or video_items,
            confidence=0.82 if video_without_captions else 0.72,
            manual_review_reason=None if video_without_captions else (
                "Caption track presence is checked, but caption quality, sync and prerecorded status require review."
            ),
            metadata={
                "video_item_count": len(video_items),
                "video_without_captions_count": len(video_without_captions),
            },
        ),
        _media_clause_finding(
            "A04",
            observations,
            "fail" if video_without_description else "partial",
            a04_evidence,
            "Provide an audio description, full text alternative, or equivalent alternative for prerecorded synchronized media.",
            video_without_description or video_items,
            confidence=0.78 if video_without_description else 0.7,
            manual_review_reason=None if video_without_description else (
                "DOM evidence can detect description tracks and transcripts, but cannot prove the alternative "
                "fully covers visual information."
            ),
            metadata={
                "video_item_count": len(video_items),
                "video_without_description_or_transcript_count": len(video_without_description),
            },
        ),
        _media_clause_finding(
            "A05",
            observations,
            "fail" if live_without_captions else "partial",
            a05_evidence,
            "Provide live captions for live synchronized media streams where present.",
            live_without_captions or live_candidates,
            confidence=0.76 if live_without_captions else 0.62,
            manual_review_reason=None if live_without_captions else (
                "Live media is inferred only from nearby text/context. Confirm whether the media is live and "
                "whether real-time captions are provided."
            ),
            metadata={
                "live_media_candidate_count": len(live_candidates),
                "live_video_without_captions_count": len(live_without_captions),
            },
        ),
        _media_clause_finding(
            "A06",
            observations,
            "fail" if video_without_description else "partial",
            a06_evidence,
            "Provide audio description for prerecorded video content where visual information is needed for comprehension.",
            video_without_description or video_items,
            confidence=0.78 if video_without_description else 0.7,
            manual_review_reason=None if video_without_description else (
                "Audio-description track/transcript evidence is checked, but visual information dependence and "
                "description adequacy require semantic review."
            ),
            metadata={
                "video_item_count": len(video_items),
                "video_without_audio_description_signal_count": len(video_without_description),
            },
        ),
    ]


def _keyboard_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("keyboard_navigation") or []
    if not observations:
        return _not_checked_finding("A21", "keyboard_navigation")
    potential_gaps = [
        observation
        for observation in observations
        if observation.get("status") == "potential_gap_observed"
    ]
    total_steps = sum(len((observation.get("signals") or {}).get("tab_sequence") or []) for observation in observations)
    if potential_gaps:
        return _finding(
            "A21",
            "fail",
            f"Keyboard traversal exposed potential gaps on {len(potential_gaps)} rendered page(s); "
            f"{total_steps} Tab traversal step(s) were recorded overall, and focusable controls were not reachable in the bounded traversal.",
            "Ensure every interactive function is reachable and operable by keyboard without requiring pointer-specific movement.",
            potential_gaps,
            "keyboard_navigation",
            0.78,
            None,
            {"potential_gap_page_count": len(potential_gaps), "tab_step_count": total_steps},
        )
    return _finding(
        "A21",
        "pass",
        f"Bounded keyboard traversal recorded {total_steps} Tab step(s) across {len(observations)} rendered page(s). "
        "No keyboard traversal gap was observed in the rendered browser evidence scope.",
        "Run clause-specific keyboard activation tests for every interactive workflow and control type.",
        observations,
        "keyboard_navigation",
        0.75,
        None,
        {"tab_step_count": total_steps},
    )


def _focus_trap_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("keyboard_navigation") or []
    if not observations:
        return _not_checked_finding("A22", "keyboard_navigation")
    suspected_trap_observations = [
        observation
        for observation in observations
        if int((observation.get("signals") or {}).get("suspected_focus_trap_count") or 0) > 0
    ]
    suspected_trap_count = sum(
        int((observation.get("signals") or {}).get("suspected_focus_trap_count") or 0)
        for observation in suspected_trap_observations
    )
    potential_gaps = [
        observation
        for observation in observations
        if observation.get("status") == "potential_gap_observed"
    ]
    total_steps = sum(len((observation.get("signals") or {}).get("tab_sequence") or []) for observation in observations)
    unique_targets = sum(
        int((observation.get("signals") or {}).get("unique_focus_targets") or 0)
        for observation in observations
    )
    if suspected_trap_observations:
        return _finding(
            "A22",
            "fail",
            f"Bounded keyboard traversal identified {suspected_trap_count} component-level focus-trap "
            f"candidate(s) on {len(suspected_trap_observations)} rendered page(s). Focus repeatedly cycled "
            "inside a dialog or custom-widget scope without an observed exit during the remaining sample.",
            "Verify keyboard exit from each identified component and provide clear instructions when a non-standard exit method is required.",
            suspected_trap_observations,
            "keyboard_navigation",
            0.86,
            None,
            {
                "suspected_focus_trap_count": suspected_trap_count,
                "suspected_focus_trap_page_count": len(suspected_trap_observations),
                "tab_step_count": total_steps,
                "unique_focus_target_count": unique_targets,
            },
        )
    if potential_gaps:
        return _finding(
            "A22",
            "partial",
            f"Bounded keyboard traversal exposed potential focus-navigation gaps on "
            f"{len(potential_gaps)} rendered page(s). A confirmed focus trap and any documented "
            "non-standard exit method still require component-level verification.",
            "Ensure keyboard focus can leave every component using standard keyboard commands, or clearly advise users of any non-standard exit method.",
            potential_gaps,
            "keyboard_navigation",
            0.78,
            "Potential focus-navigation gaps were observed, but the bounded traversal does not identify a confirmed trapped component.",
            {
                "potential_gap_page_count": len(potential_gaps),
                "suspected_focus_trap_count": 0,
                "tab_step_count": total_steps,
                "unique_focus_target_count": unique_targets,
            },
        )
    return _finding(
        "A22",
        "pass",
        f"Bounded keyboard traversal recorded {total_steps} Tab step(s) across {unique_targets} "
        f"unique focus target(s) on {len(observations)} rendered page(s), without an observed "
        "focus-navigation gap or suspected focus trap.",
        "Run component-level keyboard entry and exit tests, including embedded applications, dialogs and custom widgets.",
        observations,
        "keyboard_navigation",
        0.76,
        None,
        {
            "tab_step_count": total_steps,
            "unique_focus_target_count": unique_targets,
            "suspected_focus_trap_count": 0,
            "confirmed_focus_trap_count": 0,
        },
    )


def _keyboard_order_and_focus_findings(grouped: dict[str, list[dict[str, Any]]]) -> list[Finding]:
    observations = grouped.get("keyboard_navigation") or []
    if not observations:
        return [
            _not_checked_finding("A29", "keyboard_navigation"),
            _not_checked_finding("A33", "keyboard_navigation"),
        ]

    potential_gaps = [
        observation
        for observation in observations
        if observation.get("status") == "potential_gap_observed"
    ]
    total_steps = sum(len((observation.get("signals") or {}).get("tab_sequence") or []) for observation in observations)
    unique_targets = sum(
        int((observation.get("signals") or {}).get("unique_focus_targets") or 0)
        for observation in observations
    )
    if potential_gaps:
        order_evidence = (
            f"Bounded keyboard traversal exposed potential focus-order gaps on "
            f"{len(potential_gaps)} rendered page(s), with {total_steps} recorded Tab step(s)."
        )
        focus_evidence = (
            f"Bounded keyboard traversal exposed potential focus visibility/order gaps on "
            f"{len(potential_gaps)} rendered page(s). Visual focus styling still requires screenshot review."
        )
        reason = (
            "Potential keyboard traversal gaps were observed. Exact meaningful sequence and visible focus "
            "indicator assessment require component-level review."
        )
        return [
            _finding(
                "A29",
                "partial",
                order_evidence,
                "Ensure keyboard focus order follows the intended reading and interaction sequence.",
                potential_gaps,
                "keyboard_navigation",
                0.78,
                reason,
                {
                    "potential_gap_page_count": len(potential_gaps),
                    "tab_step_count": total_steps,
                    "unique_focus_target_count": unique_targets,
                },
            ),
            _finding(
                "A33",
                "partial",
                focus_evidence,
                "Ensure every keyboard-operable component has a visible focus indicator.",
                potential_gaps,
                "keyboard_navigation",
                0.72,
                reason,
                {
                    "potential_gap_page_count": len(potential_gaps),
                    "tab_step_count": total_steps,
                    "unique_focus_target_count": unique_targets,
                    "visual_focus_screenshot_review_required": True,
                },
            ),
        ]

    evidence = (
        f"Bounded keyboard traversal recorded {total_steps} Tab step(s) across {unique_targets} "
        f"unique focus target(s) on {len(observations)} rendered page(s), without an observed traversal gap."
    )
    return [
        _finding(
            "A29",
            "partial",
            evidence + " This supports focus-order review but does not prove semantic order is correct.",
            "Review the recorded focus sequence against visual layout and intended task order.",
            observations,
            "keyboard_navigation",
            0.76,
            "Tab-order evidence is bounded and does not prove meaningful sequence for every component.",
            {
                "tab_step_count": total_steps,
                "unique_focus_target_count": unique_targets,
                "potential_gap_page_count": 0,
            },
        ),
        _finding(
            "A33",
            "partial",
            evidence + " Visual focus-indicator adequacy still requires screenshot/style review.",
            "Verify visible focus indicators for every keyboard-operable component and state.",
            observations,
            "keyboard_navigation",
            0.7,
            "Traversal evidence confirms focus movement, but not the visual quality of focus indicators.",
            {
                "tab_step_count": total_steps,
                "unique_focus_target_count": unique_targets,
                "visual_focus_screenshot_review_required": True,
            },
        ),
    ]


def _safe_interaction_findings(grouped: dict[str, list[dict[str, Any]]]) -> list[Finding]:
    observations = grouped.get("safe_interactions") or []
    clause_configs = {
        "A20": {
            "title": "hover/focus content",
            "fix": "Verify hover/focus-triggered content is dismissible, hoverable and persistent.",
        },
        "A34": {
            "title": "gesture alternatives",
            "fix": "Provide single-pointer alternatives for gesture-based functionality.",
        },
        "A35": {
            "title": "pointer cancellation",
            "fix": "Ensure pointer actions can be cancelled or only complete on up-event where appropriate.",
        },
        "A37": {
            "title": "motion-operated functionality",
            "fix": "Provide non-motion alternatives and disable accidental motion activation where applicable.",
        },
        "A40": {
            "title": "focus context changes",
            "fix": "Ensure focus alone does not trigger unexpected changes of context.",
        },
        "A41": {
            "title": "input context changes",
            "fix": "Ensure input changes do not unexpectedly change context without warning or explicit action.",
        },
    }
    if not observations:
        return [
            _not_checked_finding(clause_id, "safe_interactions")
            for clause_id in clause_configs
        ]

    failed = [
        observation
        for observation in observations
        if observation.get("status") == "potential_gap_observed"
        or int((observation.get("signals") or {}).get("failed_count") or 0) > 0
    ]
    activated_count = sum(
        int((observation.get("signals") or {}).get("activated_count") or 0)
        for observation in observations
    )
    failed_count = sum(
        int((observation.get("signals") or {}).get("failed_count") or 0)
        for observation in observations
    )
    candidate_count = sum(
        int((observation.get("signals") or {}).get("candidate_count") or 0)
        for observation in observations
    )

    findings: list[Finding] = []
    for clause_id, config in clause_configs.items():
        if failed:
            evidence = (
                f"Safe scripted interaction evidence for {config['title']} found {failed_count} failed "
                f"allowlisted interaction(s) across {len(failed)} rendered page(s)."
            )
            confidence = 0.76
            reason = (
                "Only allowlisted non-destructive interactions were tested. The exact clause workflow "
                "and user-visible effect require review before final judgement."
            )
            source_observations = failed
        else:
            evidence = (
                f"Safe scripted interaction evidence activated {activated_count} allowlisted control(s) "
                f"from {candidate_count} candidate(s) across {len(observations)} rendered page(s), without "
                "a recorded failure. This is bounded support only."
            )
            confidence = 0.68
            reason = (
                "Positive safe-interaction evidence does not prove every gesture, pointer, motion or "
                "context-change condition satisfies the clause."
            )
            source_observations = observations
        findings.append(
            _finding(
                clause_id,
                "fail" if failed else "partial",
                evidence,
                str(config["fix"]),
                source_observations,
                "safe_interactions",
                confidence,
                None if failed else reason,
                {
                    "safe_interaction_candidate_count": candidate_count,
                    "safe_interaction_activated_count": activated_count,
                    "safe_interaction_failed_count": failed_count,
                    "current_evidence_depth": "allowlisted_safe_browser_interaction_probe",
                },
            )
        )
    return findings


def _scenario_finding(
    grouped: dict[str, list[dict[str, Any]]],
    clause_id: str,
    scenario_name: str,
    category: str,
    clean_evidence: str,
    gap_fix: str,
    clean_fix: str,
    confidence: float = 0.75,
    final_fail_on_gap: bool = False,
) -> Finding:
    observations = grouped.get(f"browser_scenario:{scenario_name}") or []
    if not observations:
        return _not_checked_finding(clause_id, f"browser_scenario:{scenario_name}")

    gap_observations = [
        observation
        for observation in observations
        if observation.get("status") == "potential_gap_observed"
    ]
    if gap_observations:
        pages = [observation.get("page_url") for observation in gap_observations]
        status = "fail" if final_fail_on_gap else "partial"
        return _finding(
            clause_id,
            status,
            f"{category} scenario observed potential layout/text loss on {len(gap_observations)} rendered page(s): "
            f"{', '.join(str(page) for page in pages[:5])}."
            + ("" if final_fail_on_gap else " Exact clause-specific verification remains pending."),
            gap_fix,
            gap_observations,
            f"browser_scenario:{scenario_name}",
            confidence,
            None
            if final_fail_on_gap
            else "Potential scenario gap observed; confirm with exact evaluator workflow before issuing a final fail.",
            {"scenario_name": scenario_name, "potential_gap_page_count": len(gap_observations)},
        )

    return _finding(
        clause_id,
        "pass",
        clean_evidence.format(page_count=len(observations)),
        clean_fix,
        observations,
        f"browser_scenario:{scenario_name}",
        confidence,
        None,
        {"scenario_name": scenario_name},
    )


def _css_disabled_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("browser_scenario:css_disabled") or []
    if not observations:
        return _not_checked_finding("Q16", "browser_scenario:css_disabled")
    zero_text = [
        observation
        for observation in observations
        if int(((observation.get("signals") or {}).get("layout") or {}).get("visible_text_length") or 0) == 0
    ]
    if zero_text:
        pages = [observation.get("page_url") for observation in zero_text]
        return _finding(
            "Q16",
            "fail",
            f"CSS-disabled scenario produced no visible text on {len(zero_text)} rendered page(s): "
            f"{', '.join(str(page) for page in pages[:5])}.",
            "Ensure content remains readable and ordered when author stylesheets fail or are disabled.",
            zero_text,
            "browser_scenario:css_disabled",
            0.9,
            None,
            {"zero_visible_text_page_count": len(zero_text)},
        )
    return _finding(
        "Q16",
        "pass",
        f"CSS-disabled scenario preserved visible text on {len(observations)} rendered sample page(s). "
        "No CSS-off blank-content failure was observed in the tested browser scenario.",
        "Verify CSS-off readability and source order across every major page template.",
        observations,
        "browser_scenario:css_disabled",
        0.78,
        None,
    )


def _scenario_findings(grouped: dict[str, list[dict[str, Any]]]) -> list[Finding]:
    return [
        _css_disabled_finding(grouped),
        _scenario_finding(
            grouped,
            "Q20",
            "print",
            "Print media",
            "Print media scenario was captured on {page_count} rendered sample page(s) without horizontal overflow.",
            "Fix print styles, A4 layout, overflow, clipping and hidden critical content before publication.",
            "Verify A4 print/PDF output manually and across major page templates.",
            0.72,
            final_fail_on_gap=True,
        ),
        _scenario_finding(
            grouped,
            "A15",
            "text_resize_200",
            "200 percent text resize",
            "Text-resize scenario was captured on {page_count} rendered sample page(s) without horizontal overflow.",
            "Ensure content remains readable and operable when text is resized to 200 percent.",
            "Run exact 200 percent text resize tests across major templates and interactive flows.",
            0.76,
            final_fail_on_gap=True,
        ),
        _scenario_finding(
            grouped,
            "A19",
            "text_spacing",
            "Text-spacing",
            "Text-spacing scenario was captured on {page_count} rendered sample page(s) without horizontal overflow.",
            "Ensure WCAG text spacing does not clip, overlap, hide or disable content.",
            "Run full text-spacing checks across major templates and dense content pages.",
            0.76,
            final_fail_on_gap=True,
        ),
    ]


def _language_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("rendered_structure") or []
    if not observations:
        return _not_checked_finding("A38", "rendered_structure")
    missing = [
        observation
        for observation in observations
        if not str((observation.get("signals") or {}).get("language") or "").strip()
    ]
    if missing:
        pages = [observation.get("page_url") for observation in missing]
        return _finding(
            "A38",
            "fail",
            f"The default page language was missing on {len(missing)} completed rendered page(s): "
            f"{', '.join(str(page) for page in pages[:5])}.",
            "Declare the correct default human language using a valid lang attribute on every page.",
            missing,
            "rendered_structure",
            0.95,
            None,
            {"missing_language_page_count": len(missing)},
        )
    languages = sorted(
        {
            str((observation.get("signals") or {}).get("language"))
            for observation in observations
        }
    )
    return _finding(
        "A38",
        "partial",
        f"Default language attributes were present on all {len(observations)} completed rendered sample page(s): "
        f"{', '.join(languages)}. Complete-site coverage remains unverified.",
        "Verify valid language declarations across every page template and dynamically generated page.",
        observations,
        "rendered_structure",
        0.9,
        "All rendered samples declare a language, but the complete site has not been rendered.",
        {"observed_languages": languages},
    )


def _heading_label_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("rendered_structure") or []
    if not observations:
        return _not_checked_finding("A32", "rendered_structure")
    empty_heading_pages = []
    label_gap_pages = []
    heading_count = 0
    form_count = 0
    missing_label_count = 0
    for observation in observations:
        signals = observation.get("signals") or {}
        headings = list(signals.get("headings") or [])
        forms = list(signals.get("forms") or [])
        heading_count += len(headings)
        form_count += len(forms)
        if any(not str(heading.get("text") or "").strip() for heading in headings):
            empty_heading_pages.append(observation)
        page_missing_labels = sum(int(form.get("unlabeled_control_count") or 0) for form in forms)
        missing_label_count += page_missing_labels
        if page_missing_labels:
            label_gap_pages.append(observation)

    affected = list({id(item): item for item in [*empty_heading_pages, *label_gap_pages]}.values())
    if affected:
        evidence = (
            f"Rendered structure found {len(empty_heading_pages)} page observation(s) with empty heading text "
            f"and {missing_label_count} unlabeled form control signal(s) across {len(label_gap_pages)} page observation(s)."
        )
        return _finding(
            "A32",
            "fail",
            evidence,
            "Ensure headings and labels describe the topic, purpose or expected input clearly.",
            affected,
            "rendered_structure",
            0.78,
            None,
            {
                "heading_count": heading_count,
                "form_count": form_count,
                "empty_heading_page_count": len(empty_heading_pages),
                "missing_label_count": missing_label_count,
            },
        )

    return _finding(
        "A32",
        "pass",
        f"Rendered structure captured {heading_count} heading(s) and {form_count} form(s) across "
        f"{len(observations)} page observation(s), without empty heading or missing-label structural signals.",
        "Review heading and label text for semantic descriptiveness against page purpose and input expectations.",
        observations,
        "rendered_structure",
        0.7,
        None,
        {
            "heading_count": heading_count,
            "form_count": form_count,
            "missing_label_count": 0,
        },
    )


def _passage_language_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("regional_text_rendering") or []
    if not observations:
        return _not_checked_finding("A39", "regional_text_rendering")
    sample_count = sum(int((observation.get("signals") or {}).get("sample_count") or 0) for observation in observations)
    risky_observations = [
        observation
        for observation in observations
        if int((observation.get("signals") or {}).get("potential_gap_sample_count") or 0) > 0
    ]
    unlabeled_samples = []
    for observation in observations:
        for sample in (observation.get("signals") or {}).get("samples") or []:
            if isinstance(sample, dict) and sample.get("scripts") and not sample.get("lang"):
                unlabeled_samples.append({**sample, "_page_url": observation.get("page_url")})

    if risky_observations or unlabeled_samples:
        evidence = (
            f"Rendered regional-language evidence captured {sample_count} script sample(s); "
            f"{len(unlabeled_samples)} sample(s) had script evidence without a local lang attribute, and "
            f"{len(risky_observations)} page observation(s) exposed rendering risk signals."
        )
        return _finding(
            "A39",
            "fail",
            evidence,
            "Mark language changes in passages and phrases using appropriate lang attributes, and verify regional-script rendering.",
            risky_observations or observations,
            "regional_text_rendering",
            0.76,
            None,
            {
                "regional_text_sample_count": sample_count,
                "unlabeled_regional_sample_count": len(unlabeled_samples),
                "rendering_risk_observation_count": len(risky_observations),
            },
        )

    return _finding(
        "A39",
        "partial",
        f"Rendered regional-language evidence captured {sample_count} script sample(s) without observed rendering risk "
        "or missing local language markers in the sampled records.",
        "Use language detection/NLP review to verify all passage-level language changes are marked correctly.",
        observations,
        "regional_text_rendering",
        0.68,
        "Positive sampled script evidence cannot prove every passage-level language change is marked.",
        {
            "regional_text_sample_count": sample_count,
            "unlabeled_regional_sample_count": 0,
        },
    )


def _status_message_finding(grouped: dict[str, list[dict[str, Any]]]) -> Finding:
    observations = grouped.get("live_region_status") or []
    if not observations:
        return _not_checked_finding("A50", "live_region_status")
    gap_observations = [
        observation
        for observation in observations
        if observation.get("status") == "potential_gap_observed"
    ]
    live_region_count = sum(int((observation.get("signals") or {}).get("live_region_count") or 0) for observation in observations)
    status_region_count = sum(int((observation.get("signals") or {}).get("status_region_count") or 0) for observation in observations)
    invalid_control_count = sum(int((observation.get("signals") or {}).get("invalid_control_count") or 0) for observation in observations)
    if gap_observations:
        return _finding(
            "A50",
            "fail",
            f"Rendered status-message evidence found {invalid_control_count} invalid-control signal(s), "
            f"but no live/status/message region on {len(gap_observations)} page observation(s).",
            "Expose validation, progress and status updates programmatically using appropriate live regions or status roles without requiring focus movement.",
            gap_observations,
            "live_region_status",
            0.8,
            None,
            {
                "live_region_count": live_region_count,
                "status_region_count": status_region_count,
                "invalid_control_count": invalid_control_count,
                "dynamic_workflow_test_pending": True,
            },
        )
    return _finding(
        "A50",
        "pass",
        f"Rendered evidence captured {live_region_count} live/status/message region(s) across "
        f"{len(observations)} page observation(s), with no invalid-control/status-region gap observed.",
        "Test representative validation, search, submission, loading and progress workflows with assistive technology.",
        observations,
        "live_region_status",
        0.68,
        None,
        {
            "live_region_count": live_region_count,
            "status_region_count": status_region_count,
            "invalid_control_count": invalid_control_count,
            "dynamic_workflow_test_pending": True,
        },
    )


def run_browser_evidence_checks(browser_evidence: dict[str, Any] | None) -> list[Finding]:
    grouped = _observations_by_category(browser_evidence)
    return [
        _cross_browser_finding(grouped),
        *_responsive_findings(grouped),
        *_scenario_findings(grouped),
        *_media_accessibility_findings(grouped),
        _autoplay_finding(grouped),
        _moving_content_finding(grouped),
        _character_shortcut_finding(grouped),
        _time_limit_finding(grouped),
        _flashing_content_finding(grouped),
        _keyboard_finding(grouped),
        _focus_trap_finding(grouped),
        *_keyboard_order_and_focus_findings(grouped),
        *_safe_interaction_findings(grouped),
        _language_finding(grouped),
        _heading_label_finding(grouped),
        _passage_language_finding(grouped),
        _status_message_finding(grouped),
    ]


def merge_browser_findings(
    existing_findings: list[dict[str, Any]],
    browser_findings: list[Finding],
    audit_mode: str | None = None,
) -> list[dict[str, Any]]:
    final_statuses = {"pass", "fail", "not_applicable"}
    browser_by_clause = {finding.clause_id: finding for finding in browser_findings}
    retained: list[dict[str, Any]] = []
    used_browser_ids: set[str] = set()

    for existing in existing_findings:
        clause_id = str(existing.get("clause_id") or "")
        browser_finding = browser_by_clause.get(clause_id)
        if browser_finding is None:
            retained.append(existing)
            continue
        existing_status = str(existing.get("status") or "")
        if existing_status in final_statuses and browser_finding.status == "partial":
            retained.append(existing)
            used_browser_ids.add(clause_id)
            continue
        used_browser_ids.add(clause_id)
        if audit_mode:
            browser_finding.audit_mode = audit_mode
        retained.append(browser_finding.to_dict())

    if audit_mode:
        for finding in browser_findings:
            finding.audit_mode = audit_mode
    return retained + [
        finding.to_dict()
        for finding in browser_findings
        if finding.clause_id not in used_browser_ids
    ]
