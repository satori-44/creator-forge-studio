"""Native Local FFmpeg Studio Engine Router: Beat/Drop Analysis, Waveforms & Fast MP4/A1 Audio Mixing."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

import sys

STUDIO_ROOT = Path(__file__).resolve().parents[2]
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from cineforge.engine.reference_analysis.audio_analysis.analyzer import AudioSyncAnalyzer

router = APIRouter(prefix="/api/studio", tags=["studio-native-engine"])

EXPORTS_DIR = STUDIO_ROOT / "clip-studio" / "exports" / "native"
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _find_ffmpeg() -> str:
    ff = shutil.which("ffmpeg")
    if not ff:
        raise HTTPException(status_code=503, detail="Local ffmpeg binary not found on PATH.")
    return ff


def _compute_waveform(wav_path: Path, bins: int = 96) -> tuple[list[float], float]:
    """Compute normalized RMS waveform envelope (0.05..1.0) from a 16-bit PCM WAV."""
    try:
        import numpy as np  # type: ignore

        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate() or 22050
            n_ch = wf.getnchannels() or 1
            sw = wf.getsampwidth()
            n_frames = wf.getnframes()
            raw = wf.readframes(n_frames)

        duration = float(n_frames / sr) if sr else 0.0
        if sw != 2 or n_frames == 0:
            return [0.15] * bins, duration

        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        if n_ch > 1:
            samples = samples.reshape(-1, n_ch).mean(axis=1)

        chunk = max(1, len(samples) // bins)
        usable = samples[: chunk * bins]
        if len(usable) < bins:
            return [0.15] * bins, duration
        rms = np.sqrt(np.mean(usable.reshape(bins, chunk) ** 2, axis=1) + 1e-12)
        peak = float(np.max(rms)) or 1.0
        norm = [round(max(0.06, min(1.0, float(v / peak))), 3) for v in rms]
        return norm, round(duration, 3)
    except Exception:
        return [0.2] * bins, 0.0


def _resolve_dimensions(ratio: str, resolution: str) -> tuple[int, int]:
    if ratio == "9:16":
        return (2160, 3840) if resolution == "4K UHD" else (1080, 1920)
    if ratio == "1:1":
        return (1080, 1080)
    if ratio == "4:5":
        return (1080, 1350)
    if resolution == "4K UHD":
        return (3840, 2160)
    if resolution == "1440p":
        return (2560, 1440)
    if resolution == "720p":
        return (1280, 720)
    return (1920, 1080)


@router.post("/analyze-audio")
async def analyze_audio(file: UploadFile = File(...)) -> dict[str, Any]:
    """Extract BPM, beat grid, musical drop timestamps, and 96-bin waveform from an uploaded audio/video file."""
    ffmpeg = _find_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="cf_audio_") as tmp:
        tmp_dir = Path(tmp)
        safe_ext = Path(file.filename or "track.bin").suffix or ".bin"
        in_path = tmp_dir / f"input{safe_ext}"
        wav_path = tmp_dir / "mono.wav"
        in_path.write_bytes(await file.read())

        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(in_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "22050",
                "-acodec",
                "pcm_s16le",
                str(wav_path),
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0 or not wav_path.exists():
            raise HTTPException(
                status_code=422,
                detail=f"FFmpeg could not decode audio track: {proc.stderr[-220:]}",
            )

        waveform, duration = _compute_waveform(wav_path, bins=96)
        analyzer = AudioSyncAnalyzer()
        analysis = analyzer.analyze_from_wav(
            video_id=Path(file.filename or "audio").stem,
            wav_path=wav_path,
            shots=[],
        )
        return {
            "ok": True,
            "filename": file.filename,
            "duration_sec": duration,
            "bpm": analysis.get("bpm", 120.0),
            "beat_timestamps": analysis.get("beat_timestamps", []),
            "drop_timestamps": analysis.get("drop_timestamps", []),
            "waveform": waveform,
            "backend": analysis.get("backend", "numpy_wav_rms"),
        }


@router.post("/render-native")
async def render_native(
    spec: str = Form(...),
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    """Native local FFmpeg MP4 render with A1 soundtrack mixing and optional 33ms drop flashes."""
    ffmpeg = _find_ffmpeg()
    try:
        payload = json.loads(spec)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid render spec JSON: {exc}")

    clips: list[dict[str, Any]] = payload.get("clips") or []
    v1_clips = sorted([c for c in clips if int(c.get("track", 0)) == 0], key=lambda c: float(c.get("start", 0)))
    a1_clips = sorted([c for c in clips if int(c.get("track", 0)) == 1], key=lambda c: float(c.get("start", 0)))
    t1_clips = sorted([c for c in clips if int(c.get("track", 0)) == 2], key=lambda c: float(c.get("start", 0)))
    if not v1_clips:
        raise HTTPException(status_code=400, detail="Add at least one video or image clip to V1 before rendering.")

    ratio = str(payload.get("ratio") or "16:9")
    resolution = str(payload.get("resolution") or "1080p")
    fps = str(payload.get("fps") or "30")
    project = str(payload.get("project") or "creator-forge")
    flash_timestamps: list[float] = [
        float(t) for t in (payload.get("flash_timestamps") or []) if isinstance(t, (int, float)) and t >= 0
    ]

    w, h = _resolve_dimensions(ratio, resolution)
    render_id = uuid.uuid4().hex[:10]
    safe_proj = "".join(ch if ch.isalnum() else "-" for ch in project.lower()).strip("-") or "creator-forge"
    out_filename = f"{safe_proj}-{ratio.replace(':', 'x')}-{render_id}.mp4"
    out_path = EXPORTS_DIR / out_filename

    with tempfile.TemporaryDirectory(prefix="cf_render_") as tmp:
        tmp_dir = Path(tmp)
        file_map: dict[str, Path] = {}
        for idx, uf in enumerate(files):
            key = uf.filename or f"asset_{idx}"
            ext = Path(key).suffix or ".bin"
            dest = tmp_dir / f"src_{idx}{ext}"
            dest.write_bytes(await uf.read())
            file_map[key] = dest

        segs: list[Path] = []
        has_image = any(str(c.get("kind", "")).lower() == "image" for c in v1_clips)
        strip_v1_audio = bool(a1_clips) or has_image

        for i, c in enumerate(v1_clips):
            asset_key = str(c.get("asset_key") or "")
            src_path = file_map.get(asset_key)
            if not src_path or not src_path.exists():
                raise HTTPException(status_code=400, detail=f"Missing uploaded media for clip asset_key={asset_key}")

            seg_out = tmp_dir / f"seg_{i}.mp4"
            length = max(0.08, float(c.get("length", 3.0)))
            source_in = max(0.0, float(c.get("sourceIn", 0.0)))
            kind = str(c.get("kind", "Video")).lower()

            speed = max(0.5, min(2.0, float(c.get("speed", 1.0) or 1.0)))
            brightness = max(-0.5, min(0.5, float(c.get("brightness", 0.0) or 0.0)))
            contrast = max(0.5, min(2.0, float(c.get("contrast", 1.0) or 1.0)))
            saturation = max(0.0, min(2.5, float(c.get("saturation", 1.0) or 1.0)))

            if kind == "image":
                base_args = ["-loop", "1", "-framerate", fps, "-t", f"{length:.3f}", "-i", str(src_path)]
            else:
                src_dur = length * speed
                base_args = ["-ss", f"{source_in:.3f}", "-i", str(src_path), "-t", f"{src_dur:.3f}"]

            vf_parts = [
                f"scale={w}:{h}:force_original_aspect_ratio=decrease",
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
                "setsar=1",
            ]
            if kind != "image" and abs(speed - 1.0) > 0.01:
                vf_parts.append(f"setpts=PTS/{speed:.3f}")
            if abs(brightness) > 0.005 or abs(contrast - 1.0) > 0.01 or abs(saturation - 1.0) > 0.01:
                vf_parts.append(f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}")
            vf_parts.extend([f"fps={fps}", "format=yuv420p"])
            vf = ",".join(vf_parts)
            cmd = [
                ffmpeg,
                "-y",
                *base_args,
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "19",
                *(["-an"] if strip_v1_audio else ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]),
                "-shortest",
                str(seg_out),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0:
                raise HTTPException(status_code=500, detail=f"Segment {i} encode failed: {proc.stderr[-260:]}")
            segs.append(seg_out)

        v1_concat = tmp_dir / "v1_concat.mp4"
        if len(segs) == 1:
            shutil.copy2(segs[0], v1_concat)
        else:
            concat_txt = tmp_dir / "concat.txt"
            concat_txt.write_text(
                "\n".join(f"file '{p.as_posix()}'" for p in segs),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(v1_concat)],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != 0:
                raise HTTPException(status_code=500, detail=f"V1 concat failed: {proc.stderr[-260:]}")

        # Optional 33ms drop flash + T1 kinetic title overlay pass on V1
        video_stage = v1_concat
        overlay_filters: list[str] = []
        if flash_timestamps:
            flash_expr = "+".join(f"between(t,{max(0.0, t):.3f},{max(0.0, t) + 0.036:.3f})" for t in flash_timestamps[:16])
            overlay_filters.append(f"eq=brightness=0.72:enable='{flash_expr}'")

        valid_titles = [t for t in t1_clips if str(t.get("titleText") or "").strip()]
        if valid_titles:
            font_candidate = Path("C:/Windows/Fonts/segoeuib.ttf")
            if not font_candidate.exists():
                font_candidate = Path("C:/Windows/Fonts/arialbd.ttf")
            font_arg = f"fontfile='{font_candidate.as_posix().replace(':', '\\:')}':" if font_candidate.exists() else ""
            for tc in valid_titles[:16]:
                raw_txt = str(tc.get("titleText") or "").strip()
                esc_txt = raw_txt.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
                t_start = max(0.0, float(tc.get("start", 0.0)))
                t_end = t_start + max(0.2, float(tc.get("length", 2.5)))
                fsize = max(18, min(140, int(tc.get("titleSize", 54) or 54)))
                fcolor = str(tc.get("titleColor") or "white").replace("'", "")
                pos = str(tc.get("titleY") or "center")
                y_expr = "h*0.16" if pos == "top" else "h*0.78" if pos == "bottom" else "(h-text_h)/2"
                overlay_filters.append(
                    f"drawtext={font_arg}text='{esc_txt}':fontcolor={fcolor}:fontsize={fsize}:"
                    f"x=(w-text_w)/2:y={y_expr}:shadowcolor=black@0.75:shadowx=2:shadowy=2:"
                    f"enable='between(t,{t_start:.3f},{t_end:.3f})'"
                )

        if overlay_filters:
            overlaid = tmp_dir / "v1_overlaid.mp4"
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(v1_concat),
                    "-vf",
                    ",".join(overlay_filters),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "19",
                    "-c:a",
                    "copy",
                    str(overlaid),
                ],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if proc.returncode == 0 and overlaid.exists():
                video_stage = overlaid

        # Optional A1 soundtrack mixing with per-clip volume + fade-in/out
        audio_mixed = False
        valid_a1 = [c for c in a1_clips if str(c.get("asset_key") or "") in file_map]
        if valid_a1:
            a_inputs: list[str] = ["-i", str(video_stage)]
            filter_parts: list[str] = []
            mix_labels: list[str] = []
            for idx, ac in enumerate(valid_a1):
                a_src = file_map[str(ac["asset_key"])]
                a_inputs.extend(["-i", str(a_src)])
                in_idx = idx + 1
                s_in = max(0.0, float(ac.get("sourceIn", 0.0)))
                a_len = max(0.1, float(ac.get("length", 10.0)))
                delay_ms = max(0, int(round(float(ac.get("start", 0.0)) * 1000)))
                vol = max(0.0, min(2.0, float(ac.get("volume", 1.0) if ac.get("volume") is not None else 1.0)))
                fade_in = max(0.0, min(a_len / 2, float(ac.get("fadeIn", 0.0) or 0.0)))
                fade_out = max(0.0, min(a_len / 2, float(ac.get("fadeOut", 0.0) or 0.0)))
                label = f"a{idx}"
                chain = [f"atrim=start={s_in:.3f}:duration={a_len:.3f}", "asetpts=PTS-STARTPTS"]
                if abs(vol - 1.0) > 0.01:
                    chain.append(f"volume={vol:.3f}")
                if fade_in > 0.02:
                    chain.append(f"afade=t=in:st=0:d={fade_in:.3f}")
                if fade_out > 0.02:
                    chain.append(f"afade=t=out:st={max(0.0, a_len - fade_out):.3f}:d={fade_out:.3f}")
                chain.append(f"adelay={delay_ms}|{delay_ms}")
                filter_parts.append(f"[{in_idx}:a]{','.join(chain)}[{label}]")
                mix_labels.append(f"[{label}]")

            if len(mix_labels) == 1:
                filter_complex = f"{filter_parts[0]};[a0]anull[aout]"
            else:
                filter_complex = (
                    ";".join(filter_parts)
                    + f";{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:dropout_transition=0[aout]"
                )

            proc = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    *a_inputs,
                    "-filter_complex",
                    filter_complex,
                    "-map",
                    "0:v:0",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-ar",
                    "48000",
                    "-shortest",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                timeout=180,
            )
            if proc.returncode != 0 or not out_path.exists():
                raise HTTPException(status_code=500, detail=f"A1 audio mux failed: {proc.stderr[-260:]}")
            audio_mixed = True
        else:
            shutil.copy2(video_stage, out_path)

    total_dur = round(max((float(c.get("start", 0)) + float(c.get("length", 0)) for c in v1_clips), default=0.0), 2)
    return {
        "ok": True,
        "render_id": out_filename,
        "download_url": f"/api/studio/renders/{out_filename}",
        "size_bytes": out_path.stat().st_size,
        "duration_sec": total_dur,
        "audio_mixed": audio_mixed,
        "flash_count": len(flash_timestamps),
        "title_count": len(valid_titles),
    }


@router.get("/renders/{filename}")
def download_native_render(filename: str) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".mp4"):
        raise HTTPException(status_code=400, detail="Invalid render filename.")
    target = (EXPORTS_DIR / filename).resolve()
    if EXPORTS_DIR.resolve() not in target.parents or not target.exists():
        raise HTTPException(status_code=404, detail="Rendered MP4 not found.")
    return FileResponse(str(target), media_type="video/mp4", filename=filename)
