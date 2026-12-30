"""Integration tests for unified Creator Forge Studio FastAPI + CINEFORGE Intelligence endpoints."""

from __future__ import annotations

import io
import json
import math
import struct
import sys
import wave
from pathlib import Path
import unittest

STUDIO_ROOT = Path(__file__).resolve().parents[4]
CLIP_STUDIO_ROOT = STUDIO_ROOT / "clip-studio"
for p in (str(STUDIO_ROOT), str(CLIP_STUDIO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from fastapi.testclient import TestClient
    from app.server import app

    HAS_FASTAPI = True
except Exception:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "FastAPI TestClient required (run with clip-studio/.venv)")
class TestUnifiedStudioAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_health_and_overview_report_90_mp4_library(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertTrue(health.json()["ok"])
        self.assertTrue(health.json()["capabilities"]["cineforge_intelligence"])

        ov = self.client.get("/api/intelligence/overview")
        self.assertEqual(ov.status_code, 200)
        body = ov.json()
        self.assertTrue(body["ok"])
        self.assertGreaterEqual(body["counts"]["creators"], 18)
        self.assertEqual(body["counts"]["downloaded_mp4s"], 90)
        self.assertEqual(body["counts"]["analyzed_videos"], 90)
        self.assertGreaterEqual(body["counts"]["principles_approved"], 10)

    def test_creators_videos_detail_and_media_security(self) -> None:
        creators = self.client.get("/api/intelligence/creators").json()
        self.assertTrue(creators["ok"])
        self.assertTrue(any(c["username"] == "areqaep" for c in creators["creators"]))

        videos = self.client.get("/api/intelligence/videos?creator=areqaep&has_media=true").json()
        self.assertEqual(videos["count"], 10)
        top = videos["videos"][0]
        self.assertIsNotNone(top["media_url"])

        detail = self.client.get(f"/api/intelligence/videos/{top['reference_id']}").json()
        self.assertTrue(detail["ok"])
        self.assertGreater(detail["analysis"]["shot_analysis"]["shot_count"], 5)

        # Path traversal must be rejected cleanly
        bad = self.client.get("/api/intelligence/media/..%2F..%2F/secret.mp4")
        self.assertIn(bad.status_code, (400, 404))

    def test_creative_director_brief_and_filmcraft_export(self) -> None:
        payload = {
            "archetype_id": "widescreen_cinema_architect",
            "target_emotion": "anticipation_and_release",
            "duration_sec": 45.0,
            "bpm": 118.0,
            "drop_timestamps": [18.5],
            "project_name": "Dune Unified Test",
        }
        res = self.client.post("/api/intelligence/creative-director/brief", json=payload)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["blueprint"]["ratio"], "16:9")
        self.assertEqual(body["blueprint"]["fps"], "24")
        self.assertTrue(any(m["kind"] == "drop" for m in body["blueprint"]["markers"]))

        exp = self.client.post("/api/intelligence/export/filmcraft-markers", json=payload)
        self.assertEqual(exp.status_code, 200)
        self.assertTrue(Path(exp.json()["file_path"]).is_file())

    def _make_test_wav_bytes(self, duration_sec: float = 2.0, sr: int = 22050) -> bytes:
        buf = io.BytesIO()
        n = int(duration_sec * sr)
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            frames = bytearray()
            for i in range(n):
                t = i / sr
                amp = 0.85 if (int(t * 2) % 2 == 0) else 0.1
                val = int(32767 * amp * math.sin(2 * math.pi * 220 * t))
                frames.extend(struct.pack("<h", max(-32767, min(32767, val))))
            wf.writeframes(bytes(frames))
        return buf.getvalue()

    def test_audio_beat_and_waveform_analysis(self) -> None:
        wav_bytes = self._make_test_wav_bytes(2.0)
        res = self.client.post(
            "/api/studio/analyze-audio",
            files={"file": ("beat_test.wav", wav_bytes, "audio/wav")},
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["ok"])
        self.assertEqual(len(body["waveform"]), 96)
        self.assertGreater(body["bpm"], 0)
        self.assertGreaterEqual(body["duration_sec"], 1.8)

    def test_native_ffmpeg_render_with_a1_audio_and_flash(self) -> None:
        from PIL import Image

        img_buf = io.BytesIO()
        Image.new("RGB", (320, 180), (16, 48, 96)).save(img_buf, format="PNG")
        wav_bytes = self._make_test_wav_bytes(1.5)
        spec = {
            "project": "native-test",
            "ratio": "16:9",
            "resolution": "720p",
            "fps": "30",
            "clips": [
                {
                    "asset_key": "asset_0.png",
                    "kind": "Image",
                    "start": 0.0,
                    "length": 1.2,
                    "sourceIn": 0.0,
                    "track": 0,
                    "brightness": 0.08,
                    "contrast": 1.15,
                    "saturation": 1.2,
                },
                {
                    "asset_key": "asset_1.wav",
                    "kind": "Audio",
                    "start": 0.0,
                    "length": 1.2,
                    "sourceIn": 0.0,
                    "track": 1,
                    "volume": 0.85,
                    "fadeIn": 0.15,
                    "fadeOut": 0.2,
                },
                {
                    "asset_key": "title",
                    "kind": "Title",
                    "start": 0.1,
                    "length": 0.9,
                    "sourceIn": 0.0,
                    "track": 2,
                    "titleText": "CINEFORGE TEST",
                    "titleSize": 48,
                    "titleColor": "#ffffff",
                    "titleY": "center",
                },
            ],
            "flash_timestamps": [0.5],
        }
        res = self.client.post(
            "/api/studio/render-native",
            data={"spec": json.dumps(spec)},
            files=[
                ("files", ("asset_0.png", img_buf.getvalue(), "image/png")),
                ("files", ("asset_1.wav", wav_bytes, "audio/wav")),
            ],
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["audio_mixed"])
        self.assertEqual(body["flash_count"], 1)
        self.assertEqual(body["title_count"], 1)
        self.assertGreater(body["size_bytes"], 3000)

        dl = self.client.get(body["download_url"])
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.headers.get("content-type"), "video/mp4")

        # Cleanup generated test render
        out_file = STUDIO_ROOT / "clip-studio" / "exports" / "native" / body["render_id"]
        if out_file.exists():
            out_file.unlink()

    def test_audience_comment_intelligence_endpoint(self) -> None:
        ref_id = "test_ref_comments_001"
        sample = "\n".join([
            "That transition was insane and the beat sync hit so hard",
            "I watched this 20 times on repeat, what movie is this?",
            "Yeah right totally smooth lol /s",
            "Pacing was too fast in the middle",
        ])
        res = self.client.post(
            f"/api/intelligence/videos/{ref_id}/comments/analyze",
            json={"raw_text": sample},
        )
        self.assertEqual(res.status_code, 200, res.text)
        insight = res.json()["insight"]
        self.assertEqual(insight["sample_size"], 4)
        self.assertGreaterEqual(insight["sarcasm_flagged_count"], 1)
        self.assertGreater(insight["technique_specific_praise_ratio"], 0)

        fetched = self.client.get(f"/api/intelligence/videos/{ref_id}/comments")
        self.assertEqual(fetched.status_code, 200)
        self.assertIsNotNone(fetched.json()["insight"])

        # Cleanup test artifact
        saved = STUDIO_ROOT / "cineforge" / "intelligence" / "tiktok_research" / "comments" / f"{ref_id}_insights.json"
        if saved.exists():
            saved.unlink()

    def test_editing_benchmark_endpoint(self) -> None:
        res = self.client.post("/api/intelligence/benchmark/run")
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["ok"])
        self.assertGreaterEqual(body["total_principles"], 10)
        self.assertGreater(body["pass_rate"], 0.5)


if __name__ == "__main__":
    unittest.main()
