"""Workflow Step 2: Rank individual edits, rank creator consistency, and build comparative cohorts."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.common.models import load_json, write_json
from cineforge.engine.research.creator_ranking.ranker import CreatorRanker
from cineforge.engine.research.discovery.discoverer import ResearchDiscoverer
from cineforge.engine.research.engagement.tracker import build_engagement_snapshot
from cineforge.engine.research.video_ranking.ranker import EditRanker


def run_discover_edits(
    *,
    creators: list[dict[str, Any]],
    candidate_videos: list[dict[str, Any]],
    output_dir: str | Path,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    creators_by_id = {c["creator_id"]: c for c in creators}
    snapshots = [
        build_engagement_snapshot(
            video=v,
            creator_followers=creators_by_id.get(v["creator_id"], {}).get("follower_count"),
        )
        for v in candidate_videos
    ]

    edit_ranker = EditRanker(weights=weights)
    ranked_snapshots = edit_ranker.rank_snapshots(snapshots)
    scores_by_video = {s["video_id"]: float(s["edit_score"]) for s in ranked_snapshots}

    cohorts = ResearchDiscoverer.assign_comparative_cohorts(
        candidate_videos,
        scores_by_video,
        creators_by_id,
    )
    ranked_creators = CreatorRanker().rank_creators(creators, ranked_snapshots)

    out = Path(output_dir)
    write_json(out / "creator_profiles.json", ranked_creators)
    write_json(out / "engagement_metrics.json", ranked_snapshots)
    write_json(out / "cohorts.json", cohorts)
    return {
        "creators": ranked_creators,
        "engagement_snapshots": ranked_snapshots,
        "cohorts": cohorts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage C-D: Rank edits/creators and assign comparative cohorts.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    res = run_discover_edits(
        creators=load_json(out / "creator_profiles.json"),
        candidate_videos=load_json(out / "discovered_candidates.json"),
        output_dir=out,
    )
    print(f"Ranked {len(res['engagement_snapshots'])} edits across {len(res['creators'])} creators.")


if __name__ == "__main__":
    main()
