"""Principle Generation Engine — converts comparative patterns into actionable rules."""

from __future__ import annotations

from typing import Any

from cineforge.engine.common.models import (
    PrincipleScope,
    ValidationStage,
    stable_id,
    utc_now_iso,
)


PRINCIPLE_TEMPLATES: dict[str, dict[str, str]] = {
    "Pre-Drop Visual Anticipation Hold": {
        "title": "Use Visual Anticipation Before a Major Musical Drop",
        "purpose": "Build dramatic suspense so the musical drop lands with emotional and kinetic release.",
        "when_appropriate": "When the soundtrack features a distinct energy buildup leading to a clear drop and the narrative has a reveal, gaze, or turning point.",
        "when_to_avoid": "Do not apply mechanically when the music has no clear buildup or when continuous uninterrupted action is required.",
        "musical_conditions": "Track contains a rising tension phrase (2-4s) followed by an abrupt energy/bass drop.",
        "storytelling_conditions": "Scene benefits from suspense, character realization, or pre-impact focus.",
        "visual_conditions": "Hold an expressive close-up, silhouette, or poised environmental moment (>=1.2s) right before cutting on the drop.",
        "test_protocol": "A/B compare pre-drop sustained hold (>=1.2s) vs constant fast cutting across 3 unseen movie-music pairs; measure suspense, beat sync, and human preference.",
    },
    "Dynamic Pacing Contrast": {
        "title": "Contrast Emotional Holds With Kinetic Cut Bursts",
        "purpose": "Prevent visual fatigue and heighten perceived speed during peaks by anchoring viewers with legible emotional beats.",
        "when_appropriate": "Narrative and character-driven edits spanning calm intro/verse phrases and high-intensity choruses or drops.",
        "when_to_avoid": "Avoid erratic duration swings that break scene geography or interrupt dialogue/eyeline readability.",
        "musical_conditions": "Track alternates low-density atmospheric bars with high-energy percussive sections.",
        "storytelling_conditions": "Story requires both character empathy and high-stakes payoff.",
        "visual_conditions": "Pair >=1.6s character/atmosphere shots with <=0.65s peak action clusters.",
        "test_protocol": "Benchmark dynamic pacing variance against uniform average-shot-length edits on unseen film clips across 2+ music genres.",
    },
    "Tight Beat-Synchronized Cutting": {
        "title": "Anchor Primary Cuts to Musical Downbeats Without Breaking Legibility",
        "purpose": "Create subconscious audio-visual cohesion that increases perceived craft polish and replay value.",
        "when_appropriate": "Rhythm-forward genres (phonk, hardtekk, hip-hop, trailer percussion, velocity edits).",
        "when_to_avoid": "Avoid forcing micro-cuts on every transient when emotional dialogue or slow atmospheric storytelling requires breathing room.",
        "musical_conditions": "Clear transient grid or percussive beat structure (>=90 BPM or strong orchestral hits).",
        "storytelling_conditions": "Emotional or physical momentum aligns with musical cadence.",
        "visual_conditions": "Land visual motion peaks or hard cuts within +/-120ms of musical beats.",
        "test_protocol": "Measure beat-sync alignment delta and blind viewer preference against unaligned cuts across unseen tracks.",
    },
    "Recurring Character Continuity Motif": {
        "title": "Anchor Short Edits With Recurring Character Visual Motifs",
        "purpose": "Create narrative cohesion and emotional payoff inside a 15-45 second runtime.",
        "when_appropriate": "Character, villain, hero, and emotional movie edits centered on transformation or conflict.",
        "when_to_avoid": "Avoid forcing repetitive shots when the edit is a multi-film montage or pure aesthetic showcase.",
        "musical_conditions": "Works across atmospheric, emotional, orchestral, and phonk tracks with clear structural callbacks.",
        "storytelling_conditions": "Arc revolves around one character's internal shift or relationship.",
        "visual_conditions": "Mirror framing, gaze direction, or color lighting between opening hook and final payoff shot.",
        "test_protocol": "Evaluate storytelling clarity and emotional payoff ratings with vs without opening-to-ending character callbacks on unseen films.",
    },
    "Resonant Ending Hold": {
        "title": "Hold the Final Payoff Shot Long Enough to Land Emotionally",
        "purpose": "Give viewers cognitive closure and trigger emotional resonance and replay desire.",
        "when_appropriate": "Edits culminating in a character expression, reveal, or thematic visual punchline.",
        "when_to_avoid": "Skip long holds when designing a seamless loop cut intended to snap directly back into frame 1.",
        "musical_conditions": "Track ends on a sustained tail, reverb decay, or resolved downbeat.",
        "storytelling_conditions": "Ending conveys aftermath, acceptance, threat, or emotional resolution.",
        "visual_conditions": "Final shot holds >=1.5s with clean framing and minimal overlay clutter.",
        "test_protocol": "Compare >=1.5s ending hold vs abrupt <0.5s cutoff on audience payoff scores across unseen edits.",
    },
}


class PrincipleGenerator:
    """Translates comparative patterns into pending-validation editing principles."""

    def generate(
        self,
        *,
        patterns: list[dict[str, Any]],
        min_lift_for_proposal: float = 0.15,
    ) -> list[dict[str, Any]]:
        now = utc_now_iso()
        principles: list[dict[str, Any]] = []

        for pattern in patterns:
            classification = pattern["classification"]
            lift = float(pattern["comparative_stats"]["discriminative_lift"])

            # Never turn failed or non-discriminative baseline patterns into positive production proposals.
            if classification in {"failed", "baseline_non_discriminative"}:
                continue
            if lift < min_lift_for_proposal and classification != "emerging":
                continue

            name = pattern["pattern_name"]
            tpl = PRINCIPLE_TEMPLATES.get(name)
            title = tpl["title"] if tpl else f"Apply {name} Under Supporting Narrative Conditions"
            scope = self._initial_scope(classification, int(pattern["independent_creator_count"]))

            principle = {
                "principle_id": stable_id("princ", pattern["pattern_id"], title),
                "version": 1,
                "title": title,
                "technique": pattern["description"],
                "purpose": tpl["purpose"] if tpl else f"Leverage {name.lower()} to reinforce narrative and audiovisual impact.",
                "when_appropriate": tpl["when_appropriate"] if tpl else f"When edit style aligns with {pattern['category']} and source footage supports clean execution.",
                "when_to_avoid": tpl["when_to_avoid"] if tpl else "Avoid mechanical overuse when music structure or narrative clarity conflicts with the technique.",
                "musical_conditions": tpl["musical_conditions"] if tpl else "Musical phrasing supports rhythmic or dynamic emphasis.",
                "storytelling_conditions": tpl["storytelling_conditions"] if tpl else "Scene progression benefits from heightened pacing or emotional focus.",
                "visual_conditions": tpl["visual_conditions"] if tpl else "Clean framing and shot continuity support the visual cue.",
                "supporting_audience_responses": list(pattern.get("audience_evidence", [])),
                "observed_exceptions": list(pattern.get("exceptions", [])),
                "test_protocol": tpl["test_protocol"] if tpl else f"Run blind A/B benchmark test applying vs omitting {name} on unseen movie-music pairs.",
                "source_pattern_ids": [pattern["pattern_id"]],
                "supporting_video_ids": list(pattern["supporting_references"]),
                "independent_creator_count": int(pattern["independent_creator_count"]),
                "scope": scope.value,
                "validation_stage": ValidationStage.PROPOSED.value,
                "benchmark_summary": None,
                "created_at": now,
                "updated_at": now,
            }
            principles.append(principle)

        return principles

    @staticmethod
    def _initial_scope(classification: str, creator_count: int) -> PrincipleScope:
        if classification == "repeated" and creator_count >= 3:
            return PrincipleScope.UNIVERSAL
        if classification == "style_specific":
            return PrincipleScope.STYLE_SPECIFIC
        if classification == "emerging":
            return PrincipleScope.EXPERIMENTAL
        return PrincipleScope.GENRE_SPECIFIC
