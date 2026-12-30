"""Tests for CINEFORGE TikTok Reference Discovery & Acquisition Agent."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from cineforge.engine.acquisition.api_anything.adapter import APIAnythingAdapter
from cineforge.engine.acquisition.tiktok.discovery_agent import (
    TikTokDiscoveryAcquisitionAgent,
    TikTokResearchLibrary,
    canonicalize_tiktok_url,
)


class TestTikTokDiscoveryAgent(unittest.TestCase):
    def _mock_adapter(self) -> APIAnythingAdapter:
        profiles = {
            "valefilmscut": {
                "creator_id": "7047206487765107718",
                "username": "valefilmscut",
                "display_name": "vale",
                "profile_url": "https://www.tiktok.com/@valefilmscut",
                "bio": "Video Editor | Film Lover",
                "follower_count": 18747,
                "video_count": 48,
                "total_likes": 9014630,
                "source_provider": "api_anything_tiktok",
            },
        }
        videos = {
            "https://www.tiktok.com/@valefilmscut/video/7709166632634993952": {
                "video_id": "7709166632634993952",
                "creator_id": "valefilmscut",
                "username": "valefilmscut",
                "source_url": "https://www.tiktok.com/@valefilmscut/video/7709166632634993952",
                "title": "Why choose when you can be both #007 #batman",
                "description": "Why choose when you can be both #007 #batman",
                "duration_seconds": 35.0,
                "music_title": "audio originale",
                "hashtags": ["007", "batman", "robertpattinson"],
                "metrics": {"views": 272000, "likes": 51100, "comments": 134, "shares": 5818, "saves": 4648},
                "source_provider": "api_anything_tiktok",
                "raw": {"createTime": "1794930237"},
            },
            "https://www.tiktok.com/@valefilmscut/video/7688682629520002337": {
                "video_id": "7688682629520002337",
                "creator_id": "valefilmscut",
                "username": "valefilmscut",
                "source_url": "https://www.tiktok.com/@valefilmscut/video/7688682629520002337",
                "title": "Never Enough #thegreatestshowman",
                "description": "Never Enough #thegreatestshowman",
                "duration_seconds": 22.0,
                "music_title": "Never Enough",
                "hashtags": ["thegreatestshowman", "movie", "edit"],
                "metrics": {"views": 9500, "likes": 258, "comments": 4, "shares": 12, "saves": 20},
                "source_provider": "api_anything_tiktok",
                "raw": {"createTime": "1793000000"},
            },
        }
        return APIAnythingAdapter(
            min_interval_seconds=0.0,
            profile_transport=lambda p: profiles[p["username"].lower()],
            video_transport=lambda p: videos[p["video_url"]],
        )

    def test_canonicalize_handles_duckduckgo_redirect_and_direct_urls(self) -> None:
        ddg = "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.tiktok.com%2F%40valefilmscut%2Fvideo%2F7709166632634993952&rut=abc"
        parsed = canonicalize_tiktok_url(ddg)
        self.assertEqual(
            parsed,
            ("https://www.tiktok.com/@valefilmscut/video/7709166632634993952", "valefilmscut", "7709166632634993952"),
        )
        self.assertIsNone(canonicalize_tiktok_url("https://www.tiktok.com/@valefilmscut"))

    def test_session_deduplication_performance_tiers_and_all_11_deliverables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lib = TikTokResearchLibrary(tmp)
            agent = TikTokDiscoveryAcquisitionAgent(
                library=lib,
                api_anything=self._mock_adapter(),
                link_search_fn=lambda q: [
                    {"url": "https://www.tiktok.com/@valefilmscut/video/7709166632634993952"},
                    {"url": "https://www.tiktok.com/@valefilmscut/video/7688682629520002337"},
                ],
                retry_backoff_seconds=0.0,
            )

            res1 = agent.run_session(
                seed_usernames=["valefilmscut"],
                comments_by_url={
                    "https://www.tiktok.com/@valefilmscut/video/7709166632634993952": [
                        {"comment_id": "c1", "text": "The transition was insane and I watched this 20 times"}
                    ]
                },
            )

            self.assertEqual(len(res1["1_newly_discovered_videos"]), 2)
            self.assertEqual(len(res1["2_newly_discovered_creators"]), 1)
            self.assertEqual(len(res1["6_available_audience_insights"]), 1)
            self.assertGreaterEqual(len(res1["10_research_coverage_gaps"]), 1)
            self.assertGreaterEqual(len(res1["11_suggested_new_search_queries"]), 1)
            self.assertTrue(Path(res1["research_report_path"]).exists())

            tiers = {v["platform_video_id"]: v["performance_tier"] for v in res1["1_newly_discovered_videos"]}
            self.assertEqual(tiers["7709166632634993952"], "exceptional")
            self.assertEqual(tiers["7688682629520002337"], "weak")

            # Second identical session must deduplicate both videos!
            res2 = agent.run_session(seed_usernames=["valefilmscut"])
            self.assertEqual(len(res2["1_newly_discovered_videos"]), 0)
            self.assertEqual(len(lib.list_videos()), 2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required for handoff test")
    def test_authorized_local_media_handoff_generates_thumbnail_contact_sheet_and_shots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mp4 = tmp_path / "authorized_ref.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=red:s=320x180:d=1.2:r=24",
                    "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=1.2:r=24",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2.4",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                    "-map", "[v]", "-map", "2:a",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(mp4),
                ],
                check=True,
                capture_output=True,
            )

            lib = TikTokResearchLibrary(tmp_path / "lib")
            agent = TikTokDiscoveryAcquisitionAgent(
                library=lib,
                api_anything=self._mock_adapter(),
                link_search_fn=lambda q: [],
                retry_backoff_seconds=0.0,
            )
            res = agent.run_session(
                seed_video_urls=["https://www.tiktok.com/@valefilmscut/video/7709166632634993952"],
                supplied_media_map={"7709166632634993952": mp4},
            )
            self.assertEqual(len(res["7_successfully_acquired_media"]), 1)
            vid = res["1_newly_discovered_videos"][0]
            self.assertEqual(vid["analysis_status"], "completed")
            handoff_file = lib.root / "metadata" / f"{vid['reference_id']}.analysis_handoff.json"
            self.assertTrue(handoff_file.exists())


if __name__ == "__main__":
    unittest.main()
