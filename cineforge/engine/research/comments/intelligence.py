"""Multi-dimensional Audience Comment Intelligence analyzer.

Classifies viewer comments across 5 taxonomy dimensions while handling:
- Internet slang ("bro cooked", "hits different", "ate", "cold")
- Sarcasm markers ("/s", "yeah right", "totally ruined it", ironic phrasing)
- Separation of generic short praise from technique-specific praise
- Contradictory audience responses preserved explicitly
- Sample-size and selection-bias caveats (comments are never treated as universal truth)
- Mandatory PII scrubbing verification
"""

from __future__ import annotations

from collections import Counter, defaultdict
import re
from typing import Any

from cineforge.engine.acquisition.comments.provider import scrub_pii
from cineforge.engine.common.models import stable_id, utc_now_iso


TAXONOMY_PATTERNS: dict[str, dict[str, tuple[str, ...]]] = {
    "emotional_response": {
        "excitement": ("hype", "chills", "goosebumps", "fire", "insane energy", "fired up"),
        "sadness": ("cried", "tears", "heartbreaking", "broke me", "sad", "pain"),
        "nostalgia": ("nostalgia", "childhood", "takes me back", "miss this", "classic"),
        "admiration": ("respect", "masterpiece", "legendary", "goat", "bro cooked", "cooked"),
        "tension": ("tension", "suspense", "edge of my seat", "nervous", "intensity"),
        "fear": ("scary", "terrifying", "chilling", "creepy", "eerie"),
        "surprise": ("did not expect", "unexpected", "plot twist", "caught me off guard"),
        "satisfaction": ("satisfying", "clean", "so smooth", "hits different", "perfection"),
        "inspiration": ("motivated", "inspired", "makes me want to"),
    },
    "creative_appreciation": {
        "editing_quality": ("editing", "edit is", "editor", "cuts are", "bro cooked", "insane edit"),
        "music_selection": ("music fits", "song fits", "track choice", "audio choice", "music is perfect"),
        "beat_synchronization": ("beat sync", "on beat", "that drop", "drop hit", "synced", "sync"),
        "transition_quality": ("transition", "transitions", "seamless", "match cut"),
        "scene_selection": ("scene choice", "scenes picked", "this scene", "scene selection"),
        "color_grading": ("color grade", "grading", "colors", "palette", "lighting"),
        "motion_effects": ("velocity", "speed ramp", "twixtor", "motion blur", "flow"),
        "storytelling": ("storytelling", "story", "arc", "narrative", "told a whole story"),
        "cinematography": ("cinematography", "framing", "visuals", "shots look"),
    },
    "narrative_response": {
        "character_attachment": ("love this character", "my favorite character", "felt for him", "felt for her"),
        "character_sympathy": ("misunderstood", "deserved better", "felt bad", "tragic"),
        "character_identification": ("literally me", "relate to", "same energy"),
        "plot_curiosity": ("what happens next", "need to watch", "curious", "what is the plot"),
        "emotional_payoff": ("felt that ending", "that ending", "ending hit", "payoff", "final shot"),
        "confusion": ("confused", "didn't understand", "makes no sense", "lost me"),
        "anticipation": ("buildup", "waiting for the drop", "build up", "anticipation"),
        "desire_for_continuation": ("part 2", "make more", "full version", "longer version", "need more"),
    },
    "audience_behavior_signals": {
        "replay_intention": ("watched this", "on repeat", "loop", "rewatched", "20 times", "10 times"),
        "sharing_intention": ("sending this", "shared", "showed my friend"),
        "saving_intention": ("saved", "bookmark", "favorite"),
        "source_movie_request": ("what movie", "movie name", "film name", "which movie", "what show", "sauce"),
        "song_request": ("what song", "song name", "track name", "audio name"),
        "tutorial_request": ("tutorial", "how did you", "what software", "presets", "after effects"),
        "similar_edit_request": ("do one for", "edit of", "make an edit", "similar edit"),
    },
    "negative_feedback": {
        "poor_pacing": ("too fast", "too slow", "pacing", "first scene was better", "rushed", "drags"),
        "excessive_effects": ("too many effects", "over-edited", "overedited", "flashing", "headache", "shake is too much"),
        "bad_scene_selection": ("wrong scene", "boring scenes", "random clips", "weak scenes"),
        "confusing_narrative": ("confusing", "no story", "disconnected", "makes no sense"),
        "weak_opening": ("weak opening", "boring start", "skip the intro", "took too long to start"),
        "unsuitable_music": ("wrong song", "music doesn't fit", "ruined by the music", "song ruins"),
        "poor_synchronization": ("off beat", "out of sync", "missed the drop", "not synced"),
        "repetitive_visuals": ("repetitive", "same clips", "recycled"),
        "unnatural_transitions": ("jarring", "awkward transition", "messy cut", "weird transition"),
    },
}

GENERIC_LOW_SIGNAL_RE = re.compile(
    r"^(?:w|fire|nice|cool|good|great|first|real|facts|bro|lol|lmao|💀+|🔥+|❤️+|😭+)\s*!*$",
    re.IGNORECASE,
)

SARCASM_MARKERS = ("/s", "yeah right", "sure buddy", "great job ruining", "totally smooth lol")


class AudienceCommentAnalyzer:
    """Extracts structured, non-PII audience insight reports with bias caveats."""

    def analyze_video_comments(
        self,
        *,
        video_id: str,
        comments: list[dict[str, Any]],
        source_provider: str = "user_comment_export",
    ) -> dict[str, Any]:
        analyzed_at = utc_now_iso()
        dimension_counts: dict[str, Counter[str]] = {
            dim: Counter() for dim in TAXONOMY_PATTERNS
        }
        example_ids: dict[tuple[str, str], list[str]] = defaultdict(list)

        low_signal_count = 0
        sarcasm_count = 0
        meaningful_count = 0
        general_praise_count = 0
        technique_specific_count = 0

        for row in comments:
            cid = str(row.get("comment_id", ""))
            clean_text = scrub_pii(str(row.get("text", "")))
            lower = clean_text.lower()
            if not lower:
                low_signal_count += 1
                continue

            if GENERIC_LOW_SIGNAL_RE.match(lower) or len(lower.split()) <= 1:
                low_signal_count += 1
                general_praise_count += 1
                continue

            is_sarcastic = any(marker in lower for marker in SARCASM_MARKERS)
            if is_sarcastic:
                sarcasm_count += 1
                # Do not credit sarcastic praise to positive dimensions.
                dimension_counts["negative_feedback"]["sarcastic_critique"] += 1
                example_ids[("negative_feedback", "sarcastic_critique")].append(cid)
                meaningful_count += 1
                continue

            matched_any = False
            matched_creative_specific = False
            for dim, labels in TAXONOMY_PATTERNS.items():
                for label, phrases in labels.items():
                    if any(phrase in lower for phrase in phrases):
                        dimension_counts[dim][label] += 1
                        if len(example_ids[(dim, label)]) < 5:
                            example_ids[(dim, label)].append(cid)
                        matched_any = True
                        if dim == "creative_appreciation" and label != "editing_quality":
                            matched_creative_specific = True

            if matched_creative_specific:
                technique_specific_count += 1
            elif "bro cooked" in lower or "masterpiece" in lower or "fire" in lower:
                general_praise_count += 1

            if matched_any:
                meaningful_count += 1
            else:
                low_signal_count += 1

        repeated: list[dict[str, Any]] = []
        for dim, counter in dimension_counts.items():
            for label, count in counter.most_common():
                if count >= 1:
                    repeated.append(
                        {
                            "label": label,
                            "count": count,
                            "dimension": dim,
                            "example_comment_ids": example_ids[(dim, label)],
                        }
                    )
        repeated.sort(key=lambda r: r["count"], reverse=True)

        contradictions: list[str] = []
        pos_creative = sum(dimension_counts["creative_appreciation"].values())
        neg_total = sum(dimension_counts["negative_feedback"].values())
        if pos_creative > 0 and neg_total > 0:
            contradictions.append(
                f"Mixed viewer reception: {pos_creative} creative appreciation signals alongside "
                f"{neg_total} negative feedback signals."
            )
        if dimension_counts["creative_appreciation"]["beat_synchronization"] > 0 and dimension_counts["negative_feedback"]["poor_synchronization"] > 0:
            contradictions.append("Viewers disagreed on beat synchronization quality.")
        if dimension_counts["narrative_response"]["emotional_payoff"] > 0 and dimension_counts["negative_feedback"]["poor_pacing"] > 0:
            contradictions.append("Viewers praised payoff while criticizing opening or mid-video pacing.")

        praise_denom = technique_specific_count + general_praise_count
        tech_ratio = round(technique_specific_count / praise_denom, 4) if praise_denom > 0 else 0.0

        caveats = [
            "Comments represent self-selected vocal viewers, not universal audience sentiment.",
            "Fandom attachment, meme repetition, and comment-ranking bias may inflate positive counts.",
        ]
        if len(comments) < 20:
            caveats.append(f"Small sample size (n={len(comments)}): treat audience signals as directional evidence only.")
        if sarcasm_count > 0:
            caveats.append(f"Detected {sarcasm_count} likely sarcastic comment(s) excluded from positive signals.")

        return {
            "analysis_id": stable_id("aud", video_id, analyzed_at),
            "video_id": video_id,
            "analyzed_at": analyzed_at,
            "source_provider": source_provider,
            "sample_size": len(comments),
            "meaningful_comment_count": meaningful_count,
            "filtered_low_signal_count": low_signal_count,
            "sarcasm_flagged_count": sarcasm_count,
            "pii_scrubbed": True,
            "dimensions": {dim: dict(counter) for dim, counter in dimension_counts.items()},
            "technique_specific_praise_ratio": tech_ratio,
            "repeated_observations": repeated[:12],
            "contradictory_responses": contradictions,
            "caveats": caveats,
        }
