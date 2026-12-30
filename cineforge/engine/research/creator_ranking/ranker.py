"""Creator Consistency Ranking — separates craft consistency from follower popularity."""

from __future__ import annotations

from collections import defaultdict
import statistics
from typing import Any


class CreatorRanker:
    """Ranks creators by portfolio consistency and craft quality, never by follower count alone."""

    def rank_creators(
        self,
        creators: list[dict[str, Any]],
        scored_snapshots: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        scores_by_creator: dict[str, list[float]] = defaultdict(list)
        creative_by_creator: dict[str, list[float]] = defaultdict(list)

        for snap in scored_snapshots:
            cid = str(snap["creator_id"])
            if snap.get("edit_score") is not None:
                scores_by_creator[cid].append(float(snap["edit_score"]))
            rubric = snap.get("creative_rubric", {})
            if "creative_editing_quality" in rubric:
                creative_by_creator[cid].append(float(rubric["creative_editing_quality"]))

        ranked: list[dict[str, Any]] = []
        for creator in creators:
            cid = str(creator["creator_id"])
            scores = scores_by_creator.get(cid, [])
            creatives = creative_by_creator.get(cid, [])

            if not scores:
                consistency = 0.0
            else:
                median_score = statistics.median(scores)
                hit_rate = sum(1 for s in scores if s >= 70.0) / len(scores)
                spread = statistics.pstdev(scores) if len(scores) > 1 else 6.0
                stability_bonus = max(0.0, 15.0 - spread)
                craft_mean = statistics.mean(creatives) if creatives else median_score
                sample_dampener = min(1.0, 0.75 + 0.125 * len(scores))
                raw_consistency = (
                    (median_score * 0.45)
                    + (craft_mean * 0.30)
                    + (hit_rate * 100.0 * 0.15)
                    + (stability_bonus * 0.67)
                ) * sample_dampener
                consistency = round(max(0.0, min(100.0, raw_consistency)), 2)

            creator["consistency_score"] = consistency
            ranked.append(creator)

        ranked.sort(
            key=lambda c: (float(c.get("consistency_score") or 0.0), len(c.get("known_video_ids", []))),
            reverse=True,
        )
        for idx, creator in enumerate(ranked, start=1):
            creator["creator_rank"] = idx
        return ranked
