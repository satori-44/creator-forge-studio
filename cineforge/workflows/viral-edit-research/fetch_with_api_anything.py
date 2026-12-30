"""Live metadata fetcher wired to real `api-anything` CLI (TikTok & YouTube read-only ops)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.acquisition.api_anything.adapter import (
    APIAnythingAdapter,
    APIAnythingCLIError,
)
from cineforge.engine.common.models import utc_now_iso, write_json


def fetch_tiktok_live(
    *,
    usernames: list[str],
    video_urls: list[str],
    output_path: str | Path,
) -> dict[str, Any]:
    adapter = APIAnythingAdapter.with_live_cli()
    creators: list[dict[str, Any]] = []
    videos: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for handle in usernames:
        try:
            creators.append(adapter.get_public_profile(handle))
        except (APIAnythingCLIError, ValueError) as exc:
            errors.append({"target": handle, "op": "tiktok.get_public_profile", "error": str(exc)})

    creator_id_by_username = {
        str(c.get("username", "")).lower(): str(c["creator_id"]) for c in creators
    }

    for url in video_urls:
        try:
            video = adapter.get_video_info(url)
            handle_key = str(video.get("username", "")).lower()
            if handle_key in creator_id_by_username:
                video["creator_id"] = creator_id_by_username[handle_key]
            video.setdefault("niche", "cinematic movie edits")
            videos.append(video)
        except (APIAnythingCLIError, ValueError) as exc:
            errors.append({"target": url, "op": "tiktok.get_video_info", "error": str(exc)})

    payload = {
        "fetched_at": utc_now_iso(),
        "platform": "tiktok",
        "source_provider": "api_anything_tiktok",
        "creators": creators,
        "videos": videos,
        "errors": errors,
    }
    write_json(output_path, payload)
    return payload


def fetch_youtube_edits_live(
    *,
    query: str,
    niche: str,
    limit: int,
    output_path: str | Path,
) -> dict[str, Any]:
    adapter = APIAnythingAdapter.with_live_cli()
    search_res = adapter.search_youtube(query, filter_code="EgQQARgE")  # Videos under 3 minutes
    hits = search_res.get("results", [])[:limit]

    creators_by_id: dict[str, dict[str, Any]] = {}
    videos: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for item in hits:
        vid = str(item.get("id") or "").strip()
        if not vid:
            continue
        try:
            detail = adapter.get_youtube_video(vid)
            detail["niche"] = niche
            videos.append(detail)
            cid = detail["creator_id"]
            if cid not in creators_by_id:
                creators_by_id[cid] = {
                    "creator_id": cid,
                    "platform": "youtube",
                    "username": detail["username"],
                    "display_name": detail["username"],
                    "profile_url": f"https://www.youtube.com/channel/{cid}",
                    "bio": "",
                    "follower_count": None,
                    "recurring_style_tags": [niche],
                    "source_provider": "api_anything_youtube",
                }
        except (APIAnythingCLIError, ValueError) as exc:
            errors.append({"target": vid, "op": "youtube.get_video", "error": str(exc)})

    payload = {
        "dataset_name": f"api_anything_youtube_{query.replace(' ', '_')}",
        "fetched_at": utc_now_iso(),
        "platform": "youtube",
        "query": query,
        "creators": list(creators_by_id.values()),
        "videos": videos,
        "errors": errors,
    }
    write_json(output_path, payload)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch live public edit metadata via api-anything CLI.")
    parser.add_argument("--platform", choices=["tiktok", "youtube"], required=True)
    parser.add_argument("--username", action="append", default=[], help="TikTok username (without @).")
    parser.add_argument("--video-url", action="append", default=[], help="TikTok video URL.")
    parser.add_argument("--query", default="cinematic movie edit", help="YouTube search query.")
    parser.add_argument("--niche", default="cinematic movie edits", help="Editing niche label.")
    parser.add_argument("--limit", type=int, default=4, help="Max YouTube videos to inspect.")
    parser.add_argument("--output", required=True, help="Output JSON path.")
    args = parser.parse_args()

    if args.platform == "tiktok":
        res = fetch_tiktok_live(
            usernames=args.username,
            video_urls=args.video_url,
            output_path=args.output,
        )
        print(
            f"TikTok api-anything fetch: creators={len(res['creators'])}, "
            f"videos={len(res['videos'])}, errors={len(res['errors'])}"
        )
    else:
        res = fetch_youtube_edits_live(
            query=args.query,
            niche=args.niche,
            limit=args.limit,
            output_path=args.output,
        )
        print(
            f"YouTube api-anything fetch: creators={len(res['creators'])}, "
            f"videos={len(res['videos'])}, errors={len(res['errors'])}"
        )


if __name__ == "__main__":
    main()
