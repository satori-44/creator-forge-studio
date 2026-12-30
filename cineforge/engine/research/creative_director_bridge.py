"""Creative Director Guidance Bridge (Section 13).

Delivers validated editing principles, style profiles, pacing & music-sync strategies,
audience insights, known mistakes, and style exceptions as non-compulsory guidance.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from cineforge.engine.common.models import ValidationStage, utc_now_iso


class CreativeDirectorBridge:
    """Packages validated research intelligence into Creative Director briefings."""

    APPROVED_STAGES = {
        ValidationStage.APPROVED.value,
        ValidationStage.VERSIONED_KNOWLEDGE.value,
    }

    def build_guidance_brief(
        self,
        *,
        principles: list[dict[str, Any]],
        patterns: list[dict[str, Any]],
        creators: list[dict[str, Any]],
        audience_insights: list[dict[str, Any]],
        target_niche: str | None = None,
        target_music_genre: str | None = None,
    ) -> dict[str, Any]:
        approved_principles = [
            p for p in principles if p.get("validation_stage") in self.APPROVED_STAGES
        ]

        pacing_strategies = [
            p for p in approved_principles if "pacing" in p["title"].lower() or "hold" in p["title"].lower()
        ]
        music_sync_strategies = [
            p
            for p in approved_principles
            if "beat" in p["title"].lower() or "drop" in p["title"].lower() or "music" in p["musical_conditions"].lower()
        ]
        storytelling_patterns = [
            p for p in approved_principles if "character" in p["title"].lower() or "ending" in p["title"].lower() or "story" in p["purpose"].lower()
        ]

        known_mistakes = [
            {
                "pattern_name": pat["pattern_name"],
                "classification": pat["classification"],
                "weak_rate": pat["comparative_stats"]["weak_rate"],
                "exceptional_rate": pat["comparative_stats"]["exceptional_rate"],
                "why_avoid": pat.get("exceptions") or ["High prevalence in weak edits or negative viewer feedback."],
            }
            for pat in patterns
            if pat["classification"] in {"failed", "baseline_non_discriminative"}
        ]

        style_exceptions = [
            {
                "principle_id": p["principle_id"],
                "title": p["title"],
                "when_to_avoid": p["when_to_avoid"],
                "observed_exceptions": p.get("observed_exceptions", []),
            }
            for p in approved_principles
        ]

        # Build niche style profiles from top creators
        style_profiles_by_niche: dict[str, list[str]] = defaultdict(list)
        for creator in creators:
            for niche in creator.get("niches", []):
                if target_niche and target_niche.lower() not in niche.lower():
                    continue
                style_profiles_by_niche[niche].extend(creator.get("recurring_style_tags", []))
        style_profiles = [
            {
                "niche": niche,
                "recurring_tags": [tag for tag, _ in Counter(tags).most_common(6)],
            }
            for niche, tags in sorted(style_profiles_by_niche.items())
        ]

        # Aggregate audience response signals
        agg_audience: dict[str, Counter[str]] = defaultdict(Counter)
        for ins in audience_insights:
            for dim, counts in ins.get("dimensions", {}).items():
                for label, cnt in counts.items():
                    agg_audience[dim][label] += int(cnt)

        return {
            "generated_at": utc_now_iso(),
            "target_niche": target_niche,
            "target_music_genre": target_music_genre,
            "advisory_notice": (
                "Research recommendations are evidence-backed guidance, NOT compulsory production rules. "
                "Evaluate every principle against the specific film footage and musical track."
            ),
            "approved_principle_count": len(approved_principles),
            "relevant_editing_principles": approved_principles,
            "style_profiles": style_profiles,
            "pacing_strategies": pacing_strategies,
            "music_sync_strategies": music_sync_strategies,
            "storytelling_patterns": storytelling_patterns,
            "audience_response_summary": {
                dim: dict(counter.most_common(5)) for dim, counter in agg_audience.items()
            },
            "known_editing_mistakes": known_mistakes,
            "style_specific_exceptions": style_exceptions,
        }
