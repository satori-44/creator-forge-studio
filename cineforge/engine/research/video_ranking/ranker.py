"""Individual Edit Ranking with configurable research prioritization weights."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


DEFAULT_EDIT_WEIGHTS: dict[str, float] = {
    "engagement_relative_to_reach": 0.20,
    "share_performance": 0.20,
    "comment_engagement": 0.15,
    "creative_editing_quality": 0.20,
    "storytelling_quality": 0.15,
    "musical_synchronization": 0.10,
}


@dataclass
class EditRanker:
    """Computes configurable individual edit prioritization scores (0-100)."""

    weights: dict[str, float] | None = None

    def __post_init__(self) -> None:
        raw = dict(self.weights or DEFAULT_EDIT_WEIGHTS)
        total = sum(raw.values())
        if total <= 0:
            raise ValueError("EditRanker weights must sum to a positive value.")
        self.normalized_weights = {k: round(v / total, 4) for k, v in raw.items()}

    def score_snapshot(self, snapshot: dict[str, Any]) -> float:
        ind = snapshot.get("normalized_indicators", {})
        rubric = snapshot.get("creative_rubric", {})

        # Normalize empirical rates onto 0-100 scales using conservative saturation ceilings.
        eng_score = min(100.0, (float(ind.get("engagement_rate", 0.0)) / 0.22) * 100.0)
        share_score = min(100.0, (float(ind.get("share_rate", 0.0)) / 0.04) * 100.0)
        comment_score = min(100.0, (float(ind.get("comment_rate", 0.0)) / 0.015) * 100.0)

        creative_score = max(0.0, min(100.0, float(rubric.get("creative_editing_quality", 50.0))))
        story_score = max(0.0, min(100.0, float(rubric.get("storytelling_quality", 50.0))))
        sync_score = max(0.0, min(100.0, float(rubric.get("musical_synchronization", 50.0))))

        w = self.normalized_weights
        score = (
            eng_score * w.get("engagement_relative_to_reach", 0.0)
            + share_score * w.get("share_performance", 0.0)
            + comment_score * w.get("comment_engagement", 0.0)
            + creative_score * w.get("creative_editing_quality", 0.0)
            + story_score * w.get("storytelling_quality", 0.0)
            + sync_score * w.get("musical_synchronization", 0.0)
        )
        rounded = round(max(0.0, min(100.0, score)), 2)
        snapshot["edit_score"] = rounded
        snapshot["score_weights"] = dict(self.normalized_weights)
        return rounded

    def rank_snapshots(self, snapshots: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for snap in snapshots:
            self.score_snapshot(snap)
        return sorted(snapshots, key=lambda s: float(s.get("edit_score") or 0.0), reverse=True)
