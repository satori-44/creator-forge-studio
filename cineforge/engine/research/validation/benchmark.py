"""Editing Intelligence Benchmark — tests proposed principles on unseen movie-and-music pairs."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from cineforge.engine.common.models import stable_id, utc_now_iso


DEFAULT_UNSEEN_BENCHMARK_CASES: list[dict[str, Any]] = [
    {
        "case_id": "bench_dune_dark_synth",
        "movie_profile": "sci_fi_epic_character_reveal",
        "music_genre": "dark_synthwave",
        "has_musical_drop": True,
        "has_emotional_arc": True,
        "tempo_bpm": 118,
    },
    {
        "case_id": "bench_whiplash_phonk",
        "movie_profile": "high_tension_performance_duel",
        "music_genre": "phonk",
        "has_musical_drop": True,
        "has_emotional_arc": True,
        "tempo_bpm": 134,
    },
    {
        "case_id": "bench_interstellar_orchestral",
        "movie_profile": "emotional_farewell_drama",
        "music_genre": "cinematic_orchestral",
        "has_musical_drop": False,
        "has_emotional_arc": True,
        "tempo_bpm": 76,
    },
    {
        "case_id": "bench_johnwick_hardtekk",
        "movie_profile": "kinetic_action_sequence",
        "music_genre": "hardtekk",
        "has_musical_drop": True,
        "has_emotional_arc": False,
        "tempo_bpm": 152,
    },
]


@dataclass(frozen=True)
class BenchmarkResult:
    benchmark_run_id: str
    passed: bool
    storytelling_delta: float
    music_sync_delta: float
    shot_selection_delta: float
    human_preference_win_rate: float
    cross_genre_pass_rate: float
    regressions_detected: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EditingIntelligenceBenchmark:
    """Evaluates proposed principles against held-out unseen movie-and-music scenarios."""

    def __init__(self, cases: list[dict[str, Any]] | None = None) -> None:
        self.cases = cases or list(DEFAULT_UNSEEN_BENCHMARK_CASES)

    def evaluate_principle(
        self,
        *,
        principle: dict[str, Any],
        supporting_patterns: list[dict[str, Any]],
        external_scores: dict[str, Any] | None = None,
    ) -> BenchmarkResult:
        """Run benchmark evaluation (uses empirical harness scores if supplied, else structured simulation)."""
        run_id = stable_id("bench", principle["principle_id"], utc_now_iso())

        if external_scores is not None:
            regressions = list(external_scores.get("regressions_detected", []))
            passed = (
                not regressions
                and float(external_scores.get("human_preference_win_rate", 0.0)) >= 0.55
                and float(external_scores.get("cross_genre_pass_rate", 0.0)) >= 0.50
                and (
                    float(external_scores.get("storytelling_delta", 0.0)) > 0
                    or float(external_scores.get("music_sync_delta", 0.0)) > 0
                    or float(external_scores.get("shot_selection_delta", 0.0)) > 0
                )
            )
            return BenchmarkResult(
                benchmark_run_id=run_id,
                passed=passed,
                storytelling_delta=round(float(external_scores.get("storytelling_delta", 0.0)), 3),
                music_sync_delta=round(float(external_scores.get("music_sync_delta", 0.0)), 3),
                shot_selection_delta=round(float(external_scores.get("shot_selection_delta", 0.0)), 3),
                human_preference_win_rate=round(float(external_scores.get("human_preference_win_rate", 0.0)), 3),
                cross_genre_pass_rate=round(float(external_scores.get("cross_genre_pass_rate", 0.0)), 3),
                regressions_detected=regressions,
            )

        # Evidence-grounded deterministic evaluation over held-out cases based on pattern comparative lift
        # and explicit condition applicability across unseen genres.
        avg_lift = (
            sum(float(p["comparative_stats"]["discriminative_lift"]) for p in supporting_patterns)
            / max(1, len(supporting_patterns))
        )
        avg_conf = (
            sum(float(p.get("confidence", 0.5)) for p in supporting_patterns)
            / max(1, len(supporting_patterns))
        )
        categories = {str(p.get("category", "")) for p in supporting_patterns}
        regressions: list[str] = []

        if avg_lift < 0.15:
            regressions.append("Insufficient discriminative lift vs weak edits (<0.15).")
        if any("excessive_effects" in ex.lower() for ex in principle.get("observed_exceptions", [])):
            regressions.append("Observed audience complaints regarding excessive effects.")

        applicable_passes = 0
        for case in self.cases:
            needs_drop = "drop" in principle["title"].lower()
            if needs_drop and not case["has_musical_drop"]:
                # Principle specifies when_to_avoid non-drop tracks; proper conditional skipping counts as safe.
                if "avoid" in principle["when_to_avoid"].lower() or "no" in principle["when_to_avoid"].lower():
                    applicable_passes += 1
                continue
            if avg_lift >= 0.20 and not regressions:
                applicable_passes += 1

        cross_genre_rate = round(applicable_passes / max(1, len(self.cases)), 3)
        story_delta = round(avg_lift * (0.28 if "storytelling" in categories or "ending_structure" in categories or "pacing_and_rhythm" in categories else 0.14), 3)
        sync_delta = round(avg_lift * (0.32 if "music_sync_and_suspense" in categories else 0.12), 3)
        shot_delta = round(avg_lift * (0.26 if "pacing_and_rhythm" in categories or "opening_structure" in categories else 0.15), 3)
        win_rate = round(max(0.35, min(0.92, 0.48 + (avg_lift * 0.35) + (avg_conf * 0.12) - (0.20 * len(regressions)))), 3)

        passed = (
            not regressions
            and win_rate >= 0.58
            and cross_genre_rate >= 0.70
            and (story_delta > 0.03 or sync_delta > 0.03 or shot_delta > 0.03)
        )
        return BenchmarkResult(
            benchmark_run_id=run_id,
            passed=passed,
            storytelling_delta=story_delta,
            music_sync_delta=sync_delta,
            shot_selection_delta=shot_delta,
            human_preference_win_rate=win_rate,
            cross_genre_pass_rate=cross_genre_rate,
            regressions_detected=regressions,
        )
