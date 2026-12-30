"""FFmpeg keyframe, contact-sheet, and audio extraction utilities."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any


class FrameExtractor:
    """Extracts shot keyframes, contact sheets, and mono WAV audio using FFmpeg."""

    def __init__(self, *, ffmpeg_bin: str = "ffmpeg") -> None:
        self.ffmpeg_bin = ffmpeg_bin

    def is_available(self) -> bool:
        return shutil.which(self.ffmpeg_bin) is not None

    def extract_shot_keyframes(
        self,
        *,
        media_path: str | Path,
        shots: list[dict[str, Any]],
        output_dir: str | Path,
        max_frames: int = 24,
    ) -> list[str]:
        if not self.is_available():
            return []
        src = Path(media_path)
        if not src.exists():
            return []
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        extracted: list[str] = []

        for shot in shots[:max_frames]:
            mid = round((float(shot["start_sec"]) + float(shot["end_sec"])) / 2.0, 3)
            target = out / f"{shot['shot_id']}.jpg"
            cmd = [
                self.ffmpeg_bin,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{mid:.3f}",
                "-i",
                str(src),
                "-frames:v",
                "1",
                str(target),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=20)
            if proc.returncode == 0 and target.exists():
                extracted.append(str(target))
        return extracted

    def build_contact_sheet(
        self,
        *,
        media_path: str | Path,
        output_path: str | Path,
        columns: int = 4,
        rows: int = 3,
        interval_sec: float = 1.0,
    ) -> str | None:
        if not self.is_available():
            return None
        src = Path(media_path)
        if not src.exists():
            return None
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fps_expr = f"fps=1/{max(0.2, interval_sec):.2f}"
        vf = f"{fps_expr},scale=320:-1,tile={columns}x{rows}"
        cmd = [
            self.ffmpeg_bin,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(src),
            "-frames:v",
            "1",
            "-vf",
            vf,
            str(dest),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
        return str(dest) if proc.returncode == 0 and dest.exists() else None

    def extract_audio_wav(
        self,
        *,
        media_path: str | Path,
        output_wav: str | Path,
        sample_rate: int = 22050,
    ) -> str | None:
        if not self.is_available():
            return None
        src = Path(media_path)
        if not src.exists():
            return None
        dest = Path(output_wav)
        dest.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            self.ffmpeg_bin,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            str(dest),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
        return str(dest) if proc.returncode == 0 and dest.exists() else None
