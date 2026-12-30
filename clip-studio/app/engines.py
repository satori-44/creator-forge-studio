from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .util import fmt_time, run_command


def ffprobe_duration(video_path: str | Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return float(json.loads(proc.stdout)["format"]["duration"])


def _transcript_text(transcription) -> str:
    for attr in ("text", "transcript", "content"):
        value = getattr(transcription, attr, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if isinstance(transcription, dict):
        for key in ("text", "transcript"):
            value = transcription.get(key)
            if isinstance(value, str):
                return value.strip()
    return ""


def _excerpt(transcript: str, start_char, end_char, limit: int = 240) -> str:
    if not transcript:
        return ""
    try:
        a = max(0, int(float(start_char)))
        b = max(a + 1, int(float(end_char)))
        text = transcript[a:b]
    except (TypeError, ValueError):
        text = transcript
    text = " ".join(text.split())
    return text[:limit] + ("…" if len(text) > limit else "")


def _tidy(candidates: list[dict], min_len: int, max_len: int, max_clips: int) -> list[dict]:
    """Clamp over-long clips, drop tiny ones, remove near-duplicates."""
    expanded: list[dict] = []
    for c in candidates:
        start, end = float(c["start"]), float(c["end"])
        if end - start < max(4.0, min_len * 0.5):
            continue
        while end - start > max_len * 1.35:
            expanded.append({**c, "start": start, "end": start + max_len})
            start += max_len
        expanded.append({**c, "start": start, "end": end})

    expanded.sort(key=lambda c: c["start"])
    result: list[dict] = []
    for c in expanded:
        if result:
            prev = result[-1]
            overlap = min(prev["end"], c["end"]) - max(prev["start"], c["start"])
            if overlap > 0.6 * min(prev["end"] - prev["start"], c["end"] - c["start"]):
                if c["end"] - c["start"] > prev["end"] - prev["start"]:
                    result[-1] = c
                continue
        result.append(c)
    return result[:max_clips]


def find_clips_clipsai(
    video_path: str | Path,
    min_len: int,
    max_len: int,
    max_clips: int,
    log,
) -> list[dict]:
    """Use Clips AI (WhisperX transcription + TextTiling topic segmentation)."""
    try:
        from clipsai import ClipFinder, Transcriber
    except ImportError as exc:
        raise RuntimeError(
            "Clips AI is not installed in this environment. "
            "Run .venv/Scripts/pip install clipsai 'whisperx@git+https://github.com/m-bain/whisperx.git' "
            "or choose the Fast local engine."
        ) from exc

    log("Transcribing with WhisperX via Clips AI (first run downloads a model)…")
    transcriber = Transcriber()
    transcription = transcriber.transcribe(audio_file_path=str(Path(video_path).resolve()))
    log("Transcription complete. Finding topic-based clips…")

    clipfinder = ClipFinder()
    found = clipfinder.find_clips(transcription=transcription)
    log(f"Clips AI proposed {len(found)} topic segment(s).")

    transcript = _transcript_text(transcription)
    candidates = []
    for clip in found:
        candidates.append(
            {
                "start": float(clip.start_time),
                "end": float(clip.end_time),
                "transcript": _excerpt(transcript, clip.start_char, clip.end_char),
                "engine": "clipsai",
            }
        )
    clips = _tidy(candidates, min_len, max_len, max_clips)
    if not clips:
        raise RuntimeError("Clips AI did not find clips within the requested length range.")
    return clips


def find_clips_local(
    video_path: str | Path,
    min_len: int,
    max_len: int,
    max_clips: int,
    log,
) -> list[dict]:
    """Fallback: split on natural pauses detected by ffmpeg silencedetect."""
    duration = ffprobe_duration(video_path)
    log(f"Duration: {fmt_time(duration)}. Detecting natural pauses…")
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-i",
            str(video_path),
            "-af",
            "silencedetect=noise=-35dB:d=0.45",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    noise = proc.stderr or ""
    silences = []
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", noise)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", noise)]
    for i, start in enumerate(starts):
        end = ends[i] if i < len(ends) else None
        if end is None:
            continue
        if end - start >= 0.45:
            silences.append((start, end))
    log(f"Found {len(silences)} natural pause(s).")

    breaks = [0.0]
    for start, end in silences:
        midpoint = (start + end) / 2
        if midpoint > breaks[-1] + min_len * 0.6 and duration - midpoint > min_len:
            breaks.append(round(midpoint, 2))
    breaks.append(duration)

    target = min(max((min_len + max_len) / 2, min_len), max_len)
    candidates: list[dict] = []
    idx = 0
    while idx < len(breaks) - 1 and len(candidates) < max_clips:
        start = breaks[idx]
        latest_end = min(start + max_len, duration)
        earliest_end = start + min_len
        if earliest_end > latest_end:
            break
        options = [b for b in breaks[idx + 1 :] if earliest_end <= b <= latest_end]
        end = min(options, key=lambda b: abs(b - (start + target))) if options else latest_end
        candidates.append(
            {"start": round(start, 2), "end": round(end, 2), "transcript": "", "engine": "local"}
        )
        idx = next((i for i, b in enumerate(breaks) if b >= end - 0.01), idx + 1)

    if len(candidates) < 2:
        candidates = []
        cursor = 0.0
        while cursor + min_len < duration and len(candidates) < max_clips:
            end = min(cursor + target, duration)
            candidates.append(
                {"start": round(cursor, 2), "end": round(end, 2), "transcript": "", "engine": "local"}
            )
            cursor = end

    clips = _tidy(candidates, min_len, max_len, max_clips)
    log(f"Built {len(clips)} clip window(s) from pauses.")
    return clips


def _speaker_aware_resize(clip_path: Path, out_path: Path, hf_token: str, log) -> bool:
    """Clips AI speaker-aware 9:16 reframing. Falls back to center crop on failure."""
    try:
        import clipsai
        from clipsai import resize

        log("Running Clips AI speaker-aware reframing (Pyannote + face detection)…")
        crops = resize(
            video_file_path=str(clip_path.resolve()),
            pyannote_auth_token=hf_token,
            aspect_ratio=(9, 16),
            samples_per_segment=5,
        )
        media_editor = clipsai.MediaEditor()
        media_file = clipsai.AudioVideoFile(str(clip_path.resolve()))
        media_editor.resize_video(
            original_video_file=media_file,
            resized_video_file_path=str(out_path.resolve()),
            width=crops.crop_width,
            height=crops.crop_height,
            segments=crops.to_dict()["segments"],
        )
        return out_path.exists() and out_path.stat().st_size > 0
    except Exception as exc:
        log(f"Speaker-aware resize unavailable ({type(exc).__name__}); using center crop.")
        return False


def trim_clip(
    video_path: str | Path,
    out_path: str | Path,
    start: float,
    end: float,
    *,
    vertical: bool = False,
    hf_token: str = "",
    speaker_aware: bool = False,
    log=None,
) -> None:
    source = Path(video_path).resolve()
    target = Path(out_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    duration = max(1.0, float(end) - float(start))

    if vertical and speaker_aware and hf_token:
        intermediate = target.with_name(target.stem + "_speaker.mp4")
        if _speaker_aware_resize(source, intermediate, hf_token, log or (lambda _: None)):
            intermediate.replace(target)
            return

    if vertical:
        video_filter = "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=30"
    else:
        video_filter = "scale=-2:720,fps=30"

    args = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(source),
        "-t",
        f"{duration:.3f}",
        "-vf",
        video_filter,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(target),
    ]
    run_command(args, log=log, timeout=1800)
    if not target.exists() or target.stat().st_size == 0:
        raise RuntimeError(f"ffmpeg produced an empty clip: {target}")


def make_thumbnail(clip_path: str | Path, thumb_path: str | Path) -> None:
    target = Path(thumb_path)
    run_command(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            "1",
            "-i",
            str(clip_path),
            "-frames:v",
            "1",
            "-vf",
            "scale=480:-2",
            "-q:v",
            "4",
            str(target),
        ],
        timeout=120,
    )
