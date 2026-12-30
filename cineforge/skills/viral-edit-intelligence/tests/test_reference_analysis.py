"""Tests for VideoRAG commercial license guard, real FFmpeg shot/frame/audio analysis."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from cineforge.engine.reference_analysis.audio_analysis.analyzer import AudioSyncAnalyzer
from cineforge.engine.reference_analysis.frame_extraction.extractor import FrameExtractor
from cineforge.engine.reference_analysis.shot_detection.detector import ShotDetector
from cineforge.engine.reference_analysis.videorag.adapter import (
    CommercialLicenseViolationError,
    VideoRAGAdapter,
)


class TestReferenceAnalysis(unittest.TestCase):
    def test_videorag_blocks_imagebind_in_commercial_mode(self) -> None:
        with self.assertRaises(CommercialLicenseViolationError):
            VideoRAGAdapter(encoder_name="imagebind", commercial_mode=True)

        # Allowed in explicit non-commercial mode
        research_adapter = VideoRAGAdapter(encoder_name="imagebind", commercial_mode=False)
        self.assertEqual(research_adapter.encoder_name, "imagebind")

    def test_videorag_segmentation_and_cross_video_retrieval(self) -> None:
        adapter = VideoRAGAdapter(encoder_name="siglip-so400m-apache2", commercial_mode=True)
        idx1 = adapter.index_video(
            video_id="v1",
            duration_seconds=65.0,
            title="Dune Paul Atreides desert reveal",
            description="Dark atmospheric desert anticipation buildup",
        )
        idx2 = adapter.index_video(
            video_id="v2",
            duration_seconds=28.0,
            title="Blade Runner desert dust reveal",
            description="Emotional synthwave climax",
        )
        self.assertEqual(idx1["segment_count"], 3)  # 30s, 30s, 5s
        self.assertEqual(idx2["segment_count"], 1)

        hits = adapter.retrieve("desert reveal", top_k=3)
        self.assertGreaterEqual(len(hits), 2)
        links = adapter.cross_video_connections()
        self.assertIn("desert", links)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required for real media test")
    def test_real_ffmpeg_shot_detection_keyframes_and_audio_wav(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            media = tmp_path / "synthetic_edit.mp4"

            # Generate a 4.5-second video with 3 stark visual scene changes + audible tones
            cmd = [
                "ffmpeg",
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f", "lavfi", "-i", "color=c=red:s=320x180:d=1.5:r=24",
                "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=1.5:r=24",
                "-f", "lavfi", "-i", "color=c=white:s=320x180:d=1.5:r=24",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=4.5",
                "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
                "-map", "[v]",
                "-map", "3:a",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                str(media),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

            vrag = VideoRAGAdapter().index_video(video_id="syn_1", duration_seconds=4.5, title="Synthetic")
            shot_doc = ShotDetector(scene_threshold=8.0).detect_from_media(
                video_id="syn_1",
                media_path=media,
                segments=vrag["segments"],
            )
            self.assertGreaterEqual(shot_doc["shot_count"], 3)
            self.assertTrue(all(s["segment_id"] is not None for s in shot_doc["shots"]))

            extractor = FrameExtractor()
            frames = extractor.extract_shot_keyframes(
                media_path=media,
                shots=shot_doc["shots"],
                output_dir=tmp_path / "frames",
            )
            self.assertGreaterEqual(len(frames), 3)

            sheet = extractor.build_contact_sheet(
                media_path=media,
                output_path=tmp_path / "sheet.jpg",
                columns=2,
                rows=2,
                interval_sec=1.0,
            )
            self.assertIsNotNone(sheet)

            wav = extractor.extract_audio_wav(media_path=media, output_wav=tmp_path / "audio.wav")
            self.assertIsNotNone(wav)

            audio_doc = AudioSyncAnalyzer().analyze_from_wav(
                video_id="syn_1",
                wav_path=wav,
                shots=shot_doc["shots"],
            )
            self.assertEqual(audio_doc["video_id"], "syn_1")
            self.assertGreaterEqual(audio_doc["duration_seconds"], 4.0)


if __name__ == "__main__":
    unittest.main()
