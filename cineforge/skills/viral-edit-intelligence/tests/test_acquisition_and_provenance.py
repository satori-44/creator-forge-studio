"""Tests for acquisition policies, API Anything, comment PII scrubbing, and provenance."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from cineforge.engine.acquisition.api_anything.adapter import APIAnythingAdapter, APIOperation
from cineforge.engine.acquisition.comments.provider import (
    ManualCommentExportProvider,
    scrub_pii,
)
from cineforge.engine.acquisition.permissions.policy import PermissionPolicy
from cineforge.engine.acquisition.provenance.ledger import ProvenanceLedger
from cineforge.engine.acquisition.ytdlp.acquirer import YtDlpAcquirer


class TestAcquisitionAndProvenance(unittest.TestCase):
    def test_permission_policy_blocks_drm_and_unauthorized_downloads(self) -> None:
        policy = PermissionPolicy()

        drm = policy.evaluate("https://www.tiktok.com/drm/widevine/123", intent="download")
        self.assertFalse(drm.allowed)
        self.assertEqual(drm.permission_status, "denied")

        unauth = policy.evaluate("https://www.tiktok.com/@editor/video/12345", intent="download")
        self.assertFalse(unauth.allowed)
        self.assertEqual(unauth.acquisition_mode, "metadata_only")

        policy.authorize_url("https://www.tiktok.com/@editor/video/12345")
        auth = policy.evaluate("https://www.tiktok.com/@editor/video/12345", intent="download")
        self.assertTrue(auth.allowed)
        self.assertEqual(auth.acquisition_mode, "authorized_download")

    def test_api_anything_documented_ops_and_write_rejection(self) -> None:
        adapter = APIAnythingAdapter(
            min_interval_seconds=0.0,
            profile_transport=lambda p: {
                "creator_id": p["username"],
                "username": p["username"],
                "profile_url": f"https://www.tiktok.com/@{p['username']}",
            },
        )
        ops = {op["name"] for op in adapter.list_operations()}
        self.assertIn("tiktok.get_public_profile", ops)
        self.assertIn("tiktok.get_video_info", ops)
        self.assertNotIn("tiktok.search_viral", ops)

        profile = adapter.get_public_profile("kairo.cuts")
        self.assertEqual(profile["username"], "kairo.cuts")

        live_adapter = APIAnythingAdapter.with_live_cli()
        configured_ops = {op["name"] for op in live_adapter.list_operations() if op["configured"]}
        self.assertTrue(
            {"tiktok.get_public_profile", "tiktok.get_video_info", "youtube.search", "youtube.get_video"}.issubset(
                configured_ops
            )
        )

        with self.assertRaises(PermissionError):
            adapter.register_operation(
                APIOperation(
                    name="tiktok.post_comment",
                    platform="tiktok",
                    read_only=False,
                    documented=False,
                    required_params=("text",),
                    expected_fields=(),
                    description="Disallowed write op",
                )
            )

    def test_comment_pii_scrubbing(self) -> None:
        dirty = "Ping @john_doe at john@example.com or 555-123-4567 https://example.com/u/1"
        clean = scrub_pii(dirty)
        self.assertNotIn("john@example.com", clean)
        self.assertNotIn("555-123-4567", clean)
        self.assertNotIn("@john_doe", clean)
        self.assertNotIn("https://example.com", clean)

        provider = ManualCommentExportProvider(
            comments_by_video={"v1": [{"comment_id": "c1", "text": dirty, "like_count": 5}]}
        )
        rows = provider.fetch_comments("v1")
        self.assertEqual(len(rows), 1)
        self.assertIn("[REDACTED_EMAIL]", rows[0]["text"])

    def test_ytdlp_acquirer_supplied_file_provenance_and_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            sample_media = tmp_path / "supplied.mp4"
            sample_media.write_bytes(b"synthetic-video-payload-bytes-for-hash-check")

            policy = PermissionPolicy()
            ledger = ProvenanceLedger(tmp_path / "ledger.jsonl")
            acquirer = YtDlpAcquirer(reference_dir=tmp_path / "refs", policy=policy, ledger=ledger)

            res = acquirer.acquire(
                video_id="vid_test_001",
                source_url="local://supplied.mp4",
                supplied_local_path=sample_media,
            )
            self.assertEqual(res.status, "supplied_local")
            self.assertIsNotNone(res.media_sha256)
            self.assertEqual(len(res.media_sha256 or ""), 64)
            self.assertTrue(ledger.has_video("vid_test_001"))

            # Unauthorized remote URL falls back to metadata_only
            remote = acquirer.acquire(
                video_id="vid_test_002",
                source_url="https://www.tiktok.com/@someone/video/999",
            )
            self.assertEqual(remote.status, "metadata_only")
            self.assertIsNone(remote.local_media_path)


if __name__ == "__main__":
    unittest.main()
