"""Visual editing craft deconstruction separating observed mechanics from inferred intent."""

from __future__ import annotations

import statistics
from typing import Any


class VisualEditingAnalyzer:
    """Deconstructs hooks, pacing curves, transitions, continuity, effects, and endings."""

    def analyze(
        self,
        *,
        video_record: dict[str, Any],
        shot_analysis: dict[str, Any],
        audio_analysis: dict[str, Any],
        videorag_index: dict[str, Any],
        editorial_notes: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        notes = editorial_notes or {}
        shots = shot_analysis.get("shots", [])
        duration = float(shot_analysis.get("duration_seconds") or video_record.get("duration_seconds") or 1.0)
        durations = [float(s["duration_sec"]) for s in shots]

        opening_shot = shots[0] if shots else None
        ending_shot = shots[-1] if shots else None
        first_cut_ts = float(shots[1]["start_sec"]) if len(shots) > 1 else duration

        pacing_variance = round(statistics.pstdev(durations), 3) if len(durations) > 1 else 0.0
        fast_shots = [s for s in shots if float(s["duration_sec"]) <= 0.65]
        long_emotional_holds = [s for s in shots if float(s["duration_sec"]) >= 1.6]
        speed_ramp_shots = [s for s in shots if str(s.get("speed_profile", "normal")) != "normal"]
        non_hard_transitions = [
            s for s in shots[1:] if str(s.get("transition_in", "hard_cut")) != "hard_cut"
        ]

        observed_techniques: list[dict[str, Any]] = []

        # 1. Opening hook pacing
        if opening_shot and float(opening_shot["duration_sec"]) <= 2.2:
            observed_techniques.append(
                {
                    "technique_key": "rapid_opening_hook",
                    "description": "Opening shot resolves or shifts within the first 2.2 seconds.",
                    "start_sec": float(opening_shot["start_sec"]),
                    "end_sec": float(opening_shot["end_sec"]),
                    "shot_id": opening_shot["shot_id"],
                    "segment_id": opening_shot.get("segment_id"),
                }
            )

        # 2. Pre-drop visual anticipation hold
        if audio_analysis.get("drop_anticipation_observed"):
            first_drop = next(
                (d for d in audio_analysis.get("drop_alignment_details", []) if d["anticipation_hold_detected"]),
                None,
            )
            if first_drop:
                drop_ts = float(first_drop["drop_timestamp_sec"])
                observed_techniques.append(
                    {
                        "technique_key": "pre_drop_anticipation_hold",
                        "description": "Sustained shot hold (>=1.2s) immediately before musical drop followed by tighter pacing.",
                        "start_sec": round(max(0.0, drop_ts - float(first_drop["preceding_shot_duration_sec"])), 3),
                        "end_sec": drop_ts,
                        "shot_id": shots[0]["shot_id"] if shots else None,
                        "segment_id": shots[0].get("segment_id") if shots else None,
                    }
                )

        # 3. High-energy micro-cut burst
        if len(fast_shots) >= 3:
            observed_techniques.append(
                {
                    "technique_key": "high_energy_micro_cuts",
                    "description": "Cluster of short shots (<=0.65s) accelerating perceived kinetic energy.",
                    "start_sec": float(fast_shots[0]["start_sec"]),
                    "end_sec": float(fast_shots[-1]["end_sec"]),
                    "shot_id": fast_shots[0]["shot_id"],
                    "segment_id": fast_shots[0].get("segment_id"),
                }
            )

        # 4. Dynamic pacing contrast (combining emotional holds + fast bursts)
        if pacing_variance >= 0.45 and long_emotional_holds and fast_shots:
            observed_techniques.append(
                {
                    "technique_key": "dynamic_pacing_contrast",
                    "description": "Deliberate contrast between sustained emotional shots (>=1.6s) and rapid kinetic cuts (<=0.65s).",
                    "start_sec": float(long_emotional_holds[0]["start_sec"]),
                    "end_sec": float(fast_shots[-1]["end_sec"]),
                    "shot_id": long_emotional_holds[0]["shot_id"],
                    "segment_id": long_emotional_holds[0].get("segment_id"),
                }
            )

        # 5. Beat-synchronized cutting
        if float(audio_analysis.get("beat_sync_ratio", 0.0)) >= 0.65 and len(shots) >= 3:
            observed_techniques.append(
                {
                    "technique_key": "tight_beat_synchronization",
                    "description": "At least 65% of shot cuts align within +/-120ms of musical beats.",
                    "start_sec": float(shots[1]["start_sec"]),
                    "end_sec": float(shots[-1]["end_sec"]),
                    "shot_id": shots[1]["shot_id"],
                    "segment_id": shots[1].get("segment_id"),
                }
            )

        # 6. Speed ramping
        if speed_ramp_shots or notes.get("speed_ramps"):
            ref_shot = speed_ramp_shots[0] if speed_ramp_shots else (shots[0] if shots else None)
            observed_techniques.append(
                {
                    "technique_key": "selective_speed_ramp",
                    "description": "Speed ramping applied on impact or reveal shots.",
                    "start_sec": float(ref_shot["start_sec"]) if ref_shot else 0.0,
                    "end_sec": float(ref_shot["end_sec"]) if ref_shot else duration,
                    "shot_id": ref_shot["shot_id"] if ref_shot else None,
                    "segment_id": ref_shot.get("segment_id") if ref_shot else None,
                }
            )

        # 7. Excessive/uniform flashy effects (important negative/control feature!)
        if notes.get("heavy_effect_overlay") or (len(non_hard_transitions) >= max(3, len(shots) // 2)):
            ref_shot = non_hard_transitions[0] if non_hard_transitions else (shots[0] if shots else None)
            observed_techniques.append(
                {
                    "technique_key": "heavy_effect_saturation",
                    "description": "High density of stylized overlays or heavy transitions across >=50% of cuts.",
                    "start_sec": float(ref_shot["start_sec"]) if ref_shot else 0.0,
                    "end_sec": float(ref_shot["end_sec"]) if ref_shot else duration,
                    "shot_id": ref_shot["shot_id"] if ref_shot else None,
                    "segment_id": ref_shot.get("segment_id") if ref_shot else None,
                }
            )

        # 8. Character motif / ending visual payoff
        if notes.get("character_continuity_motif"):
            observed_techniques.append(
                {
                    "technique_key": "character_continuity_motif",
                    "description": "Recurring character gaze, gesture, or framing callback anchoring the narrative arc.",
                    "start_sec": float(opening_shot["start_sec"]) if opening_shot else 0.0,
                    "end_sec": float(ending_shot["end_sec"]) if ending_shot else duration,
                    "shot_id": ending_shot["shot_id"] if ending_shot else None,
                    "segment_id": ending_shot.get("segment_id") if ending_shot else None,
                }
            )

        if notes.get("emotional_ending_payoff") or (ending_shot and float(ending_shot["duration_sec"]) >= 1.5):
            observed_techniques.append(
                {
                    "technique_key": "resonant_ending_hold",
                    "description": "Final shot holds >=1.5s to allow emotional or narrative landing.",
                    "start_sec": float(ending_shot["start_sec"]) if ending_shot else max(0.0, duration - 1.5),
                    "end_sec": float(ending_shot["end_sec"]) if ending_shot else duration,
                    "shot_id": ending_shot["shot_id"] if ending_shot else None,
                    "segment_id": ending_shot.get("segment_id") if ending_shot else None,
                }
            )

        # Clearly separated inferred intentions
        inferred_intentions: list[dict[str, Any]] = []
        observed_keys = {t["technique_key"] for t in observed_techniques}
        if "pre_drop_anticipation_hold" in observed_keys:
            inferred_intentions.append(
                {
                    "intention": "build_suspense_before_musical_release",
                    "basis": "pre_drop_anticipation_hold",
                    "confidence": 0.78,
                }
            )
        if "dynamic_pacing_contrast" in observed_keys:
            inferred_intentions.append(
                {
                    "intention": "balance_emotional_legibility_with_kinetic_impact",
                    "basis": "dynamic_pacing_contrast",
                    "confidence": 0.74,
                }
            )
        if "character_continuity_motif" in observed_keys:
            inferred_intentions.append(
                {
                    "intention": "reinforce_character_arc_across_short_runtime",
                    "basis": "character_continuity_motif",
                    "confidence": 0.72,
                }
            )

        return {
            "video_id": video_record["video_id"],
            "creator_id": video_record["creator_id"],
            "niche": video_record["niche"],
            "cohort": video_record["cohort"],
            "duration_seconds": round(duration, 3),
            "opening_hook": {
                "first_shot_duration_sec": float(opening_shot["duration_sec"]) if opening_shot else duration,
                "first_major_visual_event_sec": round(first_cut_ts, 3),
                "hook_type": str(notes.get("hook_type") or ("fast_cut_hook" if first_cut_ts <= 2.2 else "slow_establishing_hook")),
            },
            "pacing_profile": {
                "shot_count": len(shots),
                "cuts_per_minute": shot_analysis.get("cuts_per_minute", 0.0),
                "avg_shot_duration_sec": shot_analysis.get("avg_shot_duration_sec", 0.0),
                "pacing_stddev_sec": pacing_variance,
                "fast_shot_count": len(fast_shots),
                "emotional_hold_count": len(long_emotional_holds),
            },
            "visual_treatment": {
                "color_treatment": str(notes.get("color_treatment", "unspecified")),
                "typography": str(notes.get("typography", "none")),
                "non_hard_transition_count": len(non_hard_transitions),
                "speed_ramp_shot_count": len(speed_ramp_shots),
            },
            "ending_structure": {
                "ending_shot_duration_sec": float(ending_shot["duration_sec"]) if ending_shot else duration,
                "ending_type": str(notes.get("ending_type") or ("lingering_payoff" if ending_shot and float(ending_shot["duration_sec"]) >= 1.5 else "abrupt_cut")),
            },
            "videorag_segment_ids": [s["segment_id"] for s in videorag_index.get("segments", [])],
            "observed_techniques": observed_techniques,
            "inferred_intentions": inferred_intentions,
            "distinction_note": "observed_techniques are directly measured; inferred_intentions are interpretive hypotheses.",
        }
