"""Comparative Editing Pattern Extraction Engine.

Crucially distinguishes genuine differentiating techniques from baseline conventions
or false positives by comparing incidence across exceptional, ordinary, and weak cohorts.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from cineforge.engine.common.models import ValidationStage, stable_id


TECHNIQUE_CATALOG: dict[str, dict[str, str]] = {
    "pre_drop_anticipation_hold": {
        "name": "Pre-Drop Visual Anticipation Hold",
        "category": "music_sync_and_suspense",
        "description": "Hold a meaningful expression, environmental stillness, or character reveal (>=1.2s) immediately before a major musical drop, then tighten cut pacing on release.",
    },
    "dynamic_pacing_contrast": {
        "name": "Dynamic Pacing Contrast",
        "category": "pacing_and_rhythm",
        "description": "Alternate sustained emotional shots (>=1.6s) with rapid kinetic micro-cut clusters (<=0.65s) rather than cutting at a uniform cadence.",
    },
    "tight_beat_synchronization": {
        "name": "Tight Beat-Synchronized Cutting",
        "category": "music_sync_and_suspense",
        "description": "Align >=65% of shot cuts within +/-120ms of musical beats while preserving visual legibility.",
    },
    "rapid_opening_hook": {
        "name": "Rapid Opening Hook",
        "category": "opening_structure",
        "description": "Establish an immediate visual or kinetic shift within the first 2.2 seconds to anchor viewer retention.",
    },
    "high_energy_micro_cuts": {
        "name": "High-Energy Micro-Cut Burst",
        "category": "pacing_and_rhythm",
        "description": "Cluster three or more short shots (<=0.65s) during peak musical or action intensity.",
    },
    "selective_speed_ramp": {
        "name": "Selective Speed Ramping",
        "category": "motion_effects",
        "description": "Apply targeted velocity ramps on focal motion beats or character reveals rather than uniformly across every clip.",
    },
    "character_continuity_motif": {
        "name": "Recurring Character Continuity Motif",
        "category": "storytelling",
        "description": "Anchor short-form narratives with recurring character framing, gaze lines, or visual callbacks across opening and climax.",
    },
    "resonant_ending_hold": {
        "name": "Resonant Ending Hold",
        "category": "ending_structure",
        "description": "Hold the closing shot for at least 1.5 seconds so emotional and narrative payoff lands instead of cutting abruptly.",
    },
    "heavy_effect_saturation": {
        "name": "Heavy Effect & Transition Saturation",
        "category": "visual_effects",
        "description": "Dense stylized overlays or non-hard transitions applied across >=50% of cuts.",
    },
}


class PatternExtractor:
    """Extracts comparative editing patterns across creators, niches, and performance cohorts."""

    def extract(
        self,
        *,
        video_analyses: list[dict[str, Any]],
        audience_insights: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        insights_by_video = {a["video_id"]: a for a in audience_insights}

        cohort_totals: dict[str, int] = defaultdict(int)
        for va in video_analyses:
            cohort = str(va.get("cohort", "ordinary"))
            if cohort == "emerging_creator":
                cohort_totals["exceptional"] += 1
            elif cohort in {"exceptional", "ordinary", "weak", "experimental"}:
                cohort_totals[cohort] += 1

        technique_records: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
        for va in video_analyses:
            seen_in_video: set[str] = set()
            for obs in va.get("observed_techniques", []):
                key = str(obs["technique_key"])
                if key in seen_in_video:
                    continue
                seen_in_video.add(key)
                technique_records[key].append((va, obs))

        patterns: list[dict[str, Any]] = []
        for key, items in sorted(technique_records.items()):
            meta = TECHNIQUE_CATALOG.get(
                key,
                {
                    "name": key.replace("_", " ").title(),
                    "category": "general_editing",
                    "description": f"Observed editing technique: {key}.",
                },
            )

            video_ids = sorted({va["video_id"] for va, _ in items})
            creator_ids = sorted({va["creator_id"] for va, _ in items})
            niches = sorted({va["niche"] for va, _ in items})

            exc_hits = sum(1 for va, _ in items if va.get("cohort") in {"exceptional", "emerging_creator"})
            ord_hits = sum(1 for va, _ in items if va.get("cohort") == "ordinary")
            weak_hits = sum(1 for va, _ in items if va.get("cohort") == "weak")

            exc_rate = round(exc_hits / max(1, cohort_totals["exceptional"]), 4)
            ord_rate = round(ord_hits / max(1, cohort_totals["ordinary"]), 4)
            weak_rate = round(weak_hits / max(1, cohort_totals["weak"]), 4)
            lift = round(exc_rate - weak_rate, 4)

            classification = self._classify_pattern(
                exc_rate=exc_rate,
                ord_rate=ord_rate,
                weak_rate=weak_rate,
                lift=lift,
                creator_count=len(creator_ids),
                niche_count=len(niches),
                experimental_hits=sum(1 for va, _ in items if va.get("cohort") == "experimental"),
            )

            timestamps = [
                {
                    "video_id": va["video_id"],
                    "shot_id": obs.get("shot_id"),
                    "segment_id": obs.get("segment_id"),
                    "start_sec": float(obs.get("start_sec", 0.0)),
                    "end_sec": float(obs.get("end_sec", 0.0)),
                }
                for va, obs in items
            ]

            audience_evidence, exceptions = self._gather_audience_signals(
                video_ids=video_ids,
                insights_by_video=insights_by_video,
                weak_hits=weak_hits,
                weak_rate=weak_rate,
                exc_rate=exc_rate,
            )

            # Confidence penalizes single-creator patterns and negative/low lift.
            creator_factor = min(1.0, len(creator_ids) / 3.0)
            lift_factor = max(0.0, min(1.0, (lift + 0.25) / 1.0))
            confidence = round(max(0.1, min(0.95, (creator_factor * 0.45) + (lift_factor * 0.55))), 3)

            patterns.append(
                {
                    "pattern_id": stable_id("pat", key),
                    "pattern_name": meta["name"],
                    "description": meta["description"],
                    "category": meta["category"],
                    "classification": classification,
                    "supporting_references": video_ids,
                    "independent_creator_count": len(creator_ids),
                    "observation_timestamps": timestamps,
                    "comparative_stats": {
                        "exceptional_rate": exc_rate,
                        "ordinary_rate": ord_rate,
                        "weak_rate": weak_rate,
                        "discriminative_lift": lift,
                    },
                    "audience_evidence": audience_evidence,
                    "exceptions": exceptions,
                    "confidence": confidence,
                    "validation_status": ValidationStage.OBSERVED.value,
                }
            )

        patterns.sort(
            key=lambda p: (p["comparative_stats"]["discriminative_lift"], p["independent_creator_count"]),
            reverse=True,
        )
        return patterns

    @staticmethod
    def _classify_pattern(
        *,
        exc_rate: float,
        ord_rate: float,
        weak_rate: float,
        lift: float,
        creator_count: int,
        niche_count: int,
        experimental_hits: int,
    ) -> str:
        if lift <= -0.15 and weak_rate >= 0.4:
            return "failed"
        if exc_rate >= 0.5 and weak_rate >= 0.5 and abs(lift) < 0.20:
            # Appears heavily in both exceptional and weak edits -> NOT causal!
            return "baseline_non_discriminative"
        if lift >= 0.25 and creator_count >= 2:
            return "repeated" if niche_count >= 2 else "style_specific"
        if experimental_hits >= 1 and exc_rate >= 0.2:
            return "emerging"
        if exc_rate > 0 and creator_count == 1 and lift > 0:
            return "rare_successful"
        if exc_rate > 0 and weak_rate > 0:
            return "contradictory"
        return "style_specific"

    @staticmethod
    def _gather_audience_signals(
        *,
        video_ids: list[str],
        insights_by_video: dict[str, dict[str, Any]],
        weak_hits: int,
        weak_rate: float,
        exc_rate: float,
    ) -> tuple[list[str], list[str]]:
        pos_labels: dict[str, int] = defaultdict(int)
        neg_labels: dict[str, int] = defaultdict(int)
        for vid in video_ids:
            ins = insights_by_video.get(vid)
            if not ins:
                continue
            dims = ins.get("dimensions", {})
            for dim_name in ("emotional_response", "creative_appreciation", "narrative_response", "audience_behavior_signals"):
                for label, cnt in dims.get(dim_name, {}).items():
                    pos_labels[f"{dim_name}:{label}"] += int(cnt)
            for label, cnt in dims.get("negative_feedback", {}).items():
                neg_labels[label] += int(cnt)

        evidence = [
            f"{label} (n={cnt})"
            for label, cnt in sorted(pos_labels.items(), key=lambda kv: kv[1], reverse=True)[:5]
        ]
        exceptions: list[str] = []
        if weak_hits > 0:
            exceptions.append(
                f"Also observed in {weak_hits} weak edit(s) (weak_rate={weak_rate:.2f} vs exceptional_rate={exc_rate:.2f})."
            )
        for label, cnt in sorted(neg_labels.items(), key=lambda kv: kv[1], reverse=True)[:3]:
            exceptions.append(f"Audience negative feedback observed alongside pattern: {label} (n={cnt}).")
        return evidence, exceptions
