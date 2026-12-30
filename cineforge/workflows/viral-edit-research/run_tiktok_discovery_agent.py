"""Executable CLI for the CINEFORGE TikTok Reference Discovery & Acquisition Agent."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.acquisition.api_anything.adapter import APIAnythingAdapter
from cineforge.engine.acquisition.permissions.policy import PermissionPolicy
from cineforge.engine.acquisition.tiktok.discovery_agent import (
    DEFAULT_QUERY_FAMILIES_PATH,
    TikTokDiscoveryAcquisitionAgent,
    TikTokResearchLibrary,
)
from cineforge.engine.common.models import load_json


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a CINEFORGE TikTok Reference Discovery & Acquisition session."
    )
    parser.add_argument("--username", action="append", default=[], help="Seed TikTok creator username (without @).")
    parser.add_argument("--video-url", action="append", default=[], help="Seed TikTok video URL.")
    parser.add_argument(
        "--category",
        action="append",
        default=[],
        help="Query family key from query_families.json (e.g. cinematic_movie_edits, editing_techniques).",
    )
    parser.add_argument("--query", action="append", default=[], help="Custom discovery search query.")
    parser.add_argument("--max-videos", type=int, default=6, help="Maximum videos to fetch metadata for in this session.")
    parser.add_argument("--pace-seconds", type=float, default=2.5, help="Minimum pacing interval between api-anything calls.")
    parser.add_argument("--library-root", default=None, help="Override permanent library root path.")
    parser.add_argument("--authorize-url", action="append", default=[], help="Explicitly authorize specific video URL(s) for yt-dlp download.")
    parser.add_argument("--download-authorized", action="store_true", help="Attempt yt-dlp download for explicitly authorized URLs only.")
    args = parser.parse_args()

    families = load_json(DEFAULT_QUERY_FAMILIES_PATH)["categories"]
    query_pairs: list[tuple[str, str]] = []
    for cat_key in args.category:
        if cat_key in families:
            # Pick first query from the requested category for bounded session runs.
            query_pairs.append((cat_key, families[cat_key]["queries"][0]))
    for q in args.query:
        query_pairs.append(("custom_query", q))

    policy = PermissionPolicy()
    for url in args.authorize_url:
        policy.authorize_url(url)

    library = TikTokResearchLibrary(args.library_root)
    adapter = APIAnythingAdapter.with_live_cli(min_interval_seconds=args.pace_seconds)
    agent = TikTokDiscoveryAcquisitionAgent(
        library=library,
        api_anything=adapter,
        policy=policy,
    )

    result = agent.run_session(
        seed_usernames=args.username,
        seed_video_urls=args.video_url,
        queries=query_pairs,
        max_videos_per_session=args.max_videos,
        attempt_authorized_download=args.download_authorized,
    )

    print(
        f"Session {result['session_id']} complete | "
        f"new_videos={len(result['1_newly_discovered_videos'])} | "
        f"new_creators={len(result['2_newly_discovered_creators'])} | "
        f"acquired={len(result['7_successfully_acquired_media'])} | "
        f"failed_or_restricted={len(result['8_failed_or_restricted_acquisition_attempts'])}"
    )
    print(f"Report: {result['research_report_path']}")
    print(f"Summary: {result['session_summary_path']}")


if __name__ == "__main__":
    main()
