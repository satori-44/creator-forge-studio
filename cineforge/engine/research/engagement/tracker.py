"""Longitudinal engagement metrics tracking and reach normalization."""

from __future__ import annotations

from typing import Any

from cineforge.engine.common.models import stable_id, utc_now_iso


def build_engagement_snapshot(
    *,
    video: dict[str, Any],
    creator_followers: int | None = None,
    observed_at: str | None = None,
    creative_rubric: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Create a schema-compliant dated engagement snapshot without fabricating missing metrics."""
    ts = observed_at or utc_now_iso()
    metrics_src = video.get("metrics", video)
    views = max(0, int(metrics_src.get("views", 0)))
    likes = max(0, int(metrics_src.get("likes", 0)))
    shares = max(0, int(metrics_src.get("shares", 0)))
    comments = max(0, int(metrics_src.get("comments", 0)))
    saves_raw = metrics_src.get("saves")
    saves = max(0, int(saves_raw)) if saves_raw is not None else None

    denom = max(1, views)
    engagement_rate = round((likes + shares + comments + (saves or 0)) / denom, 5)
    share_rate = round(shares / denom, 5)
    comment_rate = round(comments / denom, 5)
    vtf = (
        round(views / creator_followers, 4)
        if creator_followers is not None and creator_followers > 0
        else None
    )

    rubric = creative_rubric or video.get("creative_rubric") or {}
    normalized_rubric = {
        "creative_editing_quality": round(float(rubric.get("creative_editing_quality", 50.0)), 2),
        "storytelling_quality": round(float(rubric.get("storytelling_quality", 50.0)), 2),
        "musical_synchronization": round(float(rubric.get("musical_synchronization", 50.0)), 2),
    }

    return {
        "snapshot_id": stable_id("snap", str(video["video_id"]), ts),
        "video_id": str(video["video_id"]),
        "creator_id": str(video["creator_id"]),
        "observed_at": ts,
        "source_provider": str(video.get("source_provider") or video.get("provenance", {}).get("source_provider") or "manual_reference_submission"),
        "metrics": {
            "views": views,
            "likes": likes,
            "shares": shares,
            "comments": comments,
            "saves": saves,
        },
        "normalized_indicators": {
            "engagement_rate": engagement_rate,
            "share_rate": share_rate,
            "comment_rate": comment_rate,
            "views_to_followers_ratio": vtf,
        },
        "creative_rubric": normalized_rubric,
        "edit_score": None,
        "score_weights": {},
    }
