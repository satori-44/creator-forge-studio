"""Frame-accurate shot detection using PySceneDetect with FFmpeg scdet fallback."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import re
import shutil
import statistics
import subprocess
from typing import Any

from cineforge.engine.common.models import stable_id


@dataclass
class ShotBoundary:
    shot_id: str
    video_id: str
    shot_index: int
    start_sec: float
    end_sec: float
    duration_sec: float
    start_frame: int
    end_frame: int
    transition_in: str
    segment_id: str | None = None
    camera_motion: str = "unknown"
    speed_profile: str = "normal"


class ShotDetector:
    """Detects individual cuts at frame accuracy to complement VideoRAG 30s segments."""

    def __init__(
        self,
        *,
        ffmpeg_bin: str = "ffmpeg",
        ffprobe_bin: str = "ffprobe",
        scene_threshold: float = 12.0,
    ) -> None:
        self.ffmpeg_bin = ffmpeg_bin
        self.ffprobe_bin = ffprobe_bin
        self.scene_threshold = scene_threshold

    def probe_video_stream(self, media_path: str | Path) -> dict[str, Any]:
        path = Path(media_path)
        if not path.exists() or shutil.which(self.ffprobe_bin) is None:
            return {"duration_sec": 0.0, "fps": 30.0, "width": 0, "height": 0}
        cmd = [
            self.ffprobe_bin,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,r_frame_rate:format=duration",
            "-of",
            "default=noprint_wrappers=1",
            str(path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=20)
        info = {"duration_sec": 0.0, "fps": 30.0, "width": 0, "height": 0}
        for line in proc.stdout.splitlines():
            if "=" not in line:
                continue
            k, v = line.strip().split("=", 1)
            if k == "duration" and v not in {"N/A", ""}:
                info["duration_sec"] = float(v)
            elif k == "width" and v.isdigit():
                info["width"] = int(v)
            elif k == "height" and v.isdigit():
                info["height"] = int(v)
            elif k == "r_frame_rate" and "/" in v:
                num, den = v.split("/", 1)
                if float(den) > 0:
                    info["fps"] = round(float(num) / float(den), 3)
        return info

    def detect_from_media(
        self,
        *,
        video_id: str,
        media_path: str | Path,
        segments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Run PySceneDetect if available, otherwise FFmpeg scdet filter."""
        path = Path(media_path)
        if not path.exists():
            raise FileNotFoundError(f"Media file not found for shot detection: {path}")

        stream = self.probe_video_stream(path)
        fps = float(stream["fps"] or 30.0)
        duration = float(stream["duration_sec"] or 1.0)

        cut_times, detector_backend = self._try_pyscenedetect(path)
        if detector_backend is None:
            cut_times, detector_backend = self._detect_with_ffmpeg_scdet(path)

        boundaries = sorted({t for t in cut_times if 0.08 < t < duration - 0.08})
        points = [0.0, *boundaries, duration]

        shots: list[ShotBoundary] = []
        for idx in range(len(points) - 1):
            start_s = round(points[idx], 3)
            end_s = round(points[idx + 1], 3)
            dur = round(max(0.033, end_s - start_s), 3)
            seg_id = self._match_segment_id(start_s, segments)
            shots.append(
                ShotBoundary(
                    shot_id=stable_id("shot", video_id, str(idx), str(start_s)),
                    video_id=video_id,
                    shot_index=idx,
                    start_sec=start_s,
                    end_sec=end_s,
                    duration_sec=dur,
                    start_frame=int(round(start_s * fps)),
                    end_frame=int(round(end_s * fps)),
                    transition_in="opening" if idx == 0 else "hard_cut",
                    segment_id=seg_id,
                )
            )
        return self._summarize(video_id, detector_backend, fps, duration, shots)

    def build_from_annotations(
        self,
        *,
        video_id: str,
        duration_seconds: float,
        shot_annotations: list[dict[str, Any]],
        fps: float = 30.0,
        segments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Build frame-accurate shot records from structured/human-provided shot timelines."""
        shots: list[ShotBoundary] = []
        for idx, row in enumerate(shot_annotations):
            start_s = round(float(row["start_sec"]), 3)
            end_s = round(float(row["end_sec"]), 3)
            dur = round(max(0.033, end_s - start_s), 3)
            seg_id = row.get("segment_id") or self._match_segment_id(start_s, segments)
            shots.append(
                ShotBoundary(
                    shot_id=str(row.get("shot_id") or stable_id("shot", video_id, str(idx), str(start_s))),
                    video_id=video_id,
                    shot_index=idx,
                    start_sec=start_s,
                    end_sec=end_s,
                    duration_sec=dur,
                    start_frame=int(round(start_s * fps)),
                    end_frame=int(round(end_s * fps)),
                    transition_in=str(row.get("transition_in") or ("opening" if idx == 0 else "hard_cut")),
                    segment_id=seg_id,
                    camera_motion=str(row.get("camera_motion", "unknown")),
                    speed_profile=str(row.get("speed_profile", "normal")),
                )
            )
        return self._summarize(video_id, "structured_annotation", fps, duration_seconds, shots)

    def _try_pyscenedetect(self, path: Path) -> tuple[list[float], str | None]:
        try:
            from scenedetect import ContentDetector, detect  # type: ignore

            scene_list = detect(str(path), ContentDetector(threshold=27.0))
            cuts = [scene[0].get_seconds() for scene in scene_list[1:]]
            return cuts, "pyscenedetect_content"
        except Exception:
            return [], None

    def _detect_with_ffmpeg_scdet(self, path: Path) -> tuple[list[float], str]:
        if shutil.which(self.ffmpeg_bin) is None:
            return [], "fallback_single_shot"
        cmd = [
            self.ffmpeg_bin,
            "-nostdin",
            "-hide_banner",
            "-i",
            str(path),
            "-vf",
            f"scdet=threshold={self.scene_threshold}",
            "-f",
            "null",
            "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=60)
        cuts: list[float] = []
        for match in re.finditer(r"lavfi\.scd\.time:\s*([0-9]+(?:\.[0-9]+)?)", proc.stderr):
            cuts.append(float(match.group(1)))
        return cuts, "ffmpeg_scdet"

    @staticmethod
    def _match_segment_id(timestamp_sec: float, segments: list[dict[str, Any]] | None) -> str | None:
        if not segments:
            return None
        for seg in segments:
            if float(seg["start_sec"]) <= timestamp_sec <= float(seg["end_sec"]):
                return str(seg["segment_id"])
        return str(segments[-1]["segment_id"])

    @staticmethod
    def _summarize(
        video_id: str,
        backend: str,
        fps: float,
        duration_sec: float,
        shots: list[ShotBoundary],
    ) -> dict[str, Any]:
        durations = [s.duration_sec for s in shots]
        cuts = max(0, len(shots) - 1)
        return {
            "video_id": video_id,
            "detector_backend": backend,
            "fps": fps,
            "duration_seconds": round(duration_sec, 3),
            "shot_count": len(shots),
            "cut_count": cuts,
            "cuts_per_minute": round((cuts / max(duration_sec, 0.1)) * 60.0, 2),
            "avg_shot_duration_sec": round(statistics.mean(durations), 3) if durations else 0.0,
            "median_shot_duration_sec": round(statistics.median(durations), 3) if durations else 0.0,
            "min_shot_duration_sec": round(min(durations), 3) if durations else 0.0,
            "max_shot_duration_sec": round(max(durations), 3) if durations else 0.0,
            "shots": [asdict(s) for s in shots],
        }
