"""Workflow Step 3: Normalize reference video catalog metadata & provenance envelopes."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from cineforge.engine.common.models import load_json, utc_now_iso, write_json


def run_collect_metadata(
    *,
    candidate_videos: list[dict[str, Any]],
    output_dir: str | Path,
) -> list[dict[str, Any]]:
    now = utc_now_iso()
    catalog: list[dict[str, Any]] = []
    seen: set[str] = set()

    for raw in candidate_videos:
        vid = str(raw["video_id"])
        if vid in seen:
            continue
        seen.add(vid)
        source_provider = str(raw.get("source_provider") or "manual_reference_submission")
        catalog.append(
            {
                "video_id": vid,
                "creator_id": str(raw["creator_id"]),
                "platform": str(raw.get("platform", "tiktok")),
                "source_url": str(raw["source_url"]),
                "title": str(raw.get("title", "")),
                "description": str(raw.get("description", "")),
                "niche": str(raw.get("niche", "cinematic movie edits")),
                "cohort": str(raw.get("cohort", "ordinary")),
                "duration_seconds": float(raw.get("duration_seconds", 15.0)),
                "music_title": raw.get("music_title"),
                "music_genre": raw.get("music_genre"),
                "sound_id": raw.get("sound_id"),
                "source_movie": raw.get("source_movie"),
                "hashtags": list(raw.get("hashtags", [])),
                "published_at": str(raw.get("published_at") or now),
                "discovered_at": str(raw.get("discovered_at") or now),
                "local_media_path": None,
                "media_sha256": None,
                "provenance": {
                    "source_provider": source_provider,
                    "acquisition_mode": "metadata_only",
                    "permission_status": "metadata_only",
                    "permission_reason": "Pending policy evaluation for media acquisition.",
                    "license_notes": "",
                    "retrieved_at": now,
                },
            }
        )

    write_json(Path(output_dir) / "reference_video_catalog.json", catalog)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description="Build normalized reference_video_catalog.json.")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    out = Path(args.output_dir)
    catalog = run_collect_metadata(
        candidate_videos=load_json(out / "discovered_candidates.json"),
        output_dir=out,
    )
    print(f"Collected metadata for {len(catalog)} unique reference videos.")


if __name__ == "__main__":
    main()
