"""FilmCraft assembly bridge — the final editor that puts it all together.

FilmCraft (ArtCraft suite) exposes a scriptable headless CLI. This module builds
a JSONL command script that:
  1. creates a new project,
  2. imports selected clips (+ optional narration and music),
  3. creates a 9:16 or 16:9 sequence,
  4. places clips back-to-back on V1, narration on A1, music on A2,
  5. adds an optional title text overlay and cross-dissolve transitions,
  6. exports the finished MP4 via file.exportMedia.

The installed CLI is at C:/Program Files/ArtCraft/FilmCraft/filmcraft-cli.exe
(or a configurable path in data/config.json).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from . import config

DEFAULT_CLI = r"C:\Program Files\ArtCraft\FilmCraft\filmcraft-cli.exe"


class FilmCraftError(RuntimeError):
    pass


def cli_path() -> str:
    configured = config.load().get("filmcraft", {}).get("cli_path", "")
    if configured and Path(configured).exists():
        return configured
    if Path(DEFAULT_CLI).exists():
        return DEFAULT_CLI
    found = shutil.which("filmcraft-cli")
    if found:
        return found
    raise FilmCraftError("FilmCraft CLI not found — set its path in Connections")


def available() -> bool:
    try:
        cli_path()
        return True
    except FilmCraftError:
        return False


def version() -> str:
    try:
        out = subprocess.check_output([cli_path(), "--version"], text=True, timeout=15)
        return out.strip().splitlines()[-1]
    except Exception:
        return "unknown"


def _cmd(command: str, params: dict) -> str:
    return json.dumps({"id": command, "params": params}, ensure_ascii=False)


def build_script(clips: list[Path], out: Path, *, title: str = "",
                 narration: Path | None = None, music: Path | None = None,
                 vertical: bool = False, fps: float = 30.0,
                 transitions: bool = False, music_volume_db: float = -12.0) -> str:
    """Build a FilmCraft JSONL assembly script. Item IDs are deterministic."""
    width, height = (1080, 1920) if vertical else (1920, 1080)

    # Import order: clips first (1..N), narration (N+1), music (N+2)
    paths = [str(p) for p in clips]
    narration_idx = len(clips) + 1 if narration else None
    music_idx = len(clips) + 1 + (1 if narration else 0) if music else None
    if narration:
        paths.append(str(narration))
    if music:
        paths.append(str(music))

    lines = [
        _cmd("file.newProject", {"name": "Clipforge Assembly"}),
        _cmd("file.import", {"paths": paths}),
        _cmd("file.newSequence", {
            "name": "Clipforge Final", "width": width, "height": height,
            "fps": fps, "video": 3, "audio": 3,
        }),
    ]

    # V1: clips back-to-back starting at 0
    lines.append(_cmd("timeline.place", {
        "items": list(range(1, len(clips) + 1)), "track": "V1", "time": 0,
    }))

    # A1: narration (voice-over) from 0
    if narration_idx:
        lines.append(_cmd("timeline.place", {
            "item": narration_idx, "track": "A1", "time": 0,
            "video": False, "audio": True,
        }))

    # A2: background music, lowered in volume
    if music_idx:
        lines.append(_cmd("timeline.place", {
            "item": music_idx, "track": "A2", "time": 0,
            "video": False, "audio": True,
        }))
        lines.append(_cmd("timeline.setTrack", {
            "track": "A2", "volumeDb": music_volume_db,
        }))

    # Optional title overlay at the start
    if title:
        tx = width // 2
        ty = int(height * (0.18 if vertical else 0.82))
        size = int(width * 0.075)
        lines.append(_cmd("graphics.newText", {
            "text": title, "size": size, "seconds": 3,
            "position": [tx, ty],
        }))

    # Cross-dissolves between adjacent clips
    if transitions and len(clips) > 1:
        # Clips placed back-to-back produce sequential clip IDs; add dissolve at
        # each internal cut using the clip starting at that cut.
        for i in range(1, len(clips)):
            lines.append(_cmd("sequence.applyVideoTransition", {
                "clip": 10 + i, "effect": "cross_dissolve",
                "frames": int(fps * 0.5), "edge": "in", "align": "center",
            }))

    lines.append(_cmd("file.exportMedia", {
        "path": str(out), "format": "h264", "range": "entire", "wait": True,
        "width": width, "height": height,
    }))
    return "\n".join(lines) + "\n"


def assemble(job: object) -> dict:
    """Run a FilmCraft assembly job. Expects a Job-like object with .payload and .log."""
    payload = job.payload
    job_id = payload["job_id"]
    clip_ids = payload.get("clip_ids") or []

    clips_path = config.MEDIA_DIR / job_id / "clips.json"
    if not clips_path.exists():
        raise FilmCraftError(f"No clips found for job {job_id}")
    data = json.loads(clips_path.read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in data.get("clips", [])}

    source_clips: list[Path] = []
    for cid in clip_ids:
        entry = by_id.get(cid)
        if not entry:
            raise FilmCraftError(f"Clip {cid} not found")
        p = Path(entry["file"])
        if not p.exists():
            raise FilmCraftError(f"Clip file missing: {p}")
        source_clips.append(p)
    if not source_clips:
        raise FilmCraftError("Select at least one clip to assemble")

    narration = None
    narration_path = payload.get("narration_url", "")
    if narration_path:
        narration = config.MEDIA_DIR / "audio" / Path(narration_path).name
        if not narration.exists():
            raise FilmCraftError(f"Narration file not found: {narration.name}")

    music_path = payload.get("music_url", "")
    music = None
    if music_path:
        candidate = config.MEDIA_DIR / "audio" / Path(music_path).name
        if candidate.exists():
            music = candidate

    out_dir = config.MEDIA_DIR / job_id / "assembly"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / payload.get("out_name", "final_cut.mp4")

    vertical = bool(payload.get("vertical", data.get("vertical", False)))
    script = build_script(
        source_clips, out,
        title=payload.get("title", ""),
        narration=narration,
        music=music,
        vertical=vertical,
        fps=float(payload.get("fps", 30)),
        transitions=bool(payload.get("transitions", False)),
        music_volume_db=float(payload.get("music_volume_db", -12)),
    )
    script_path = out_dir / "assembly.jsonl"
    script_path.write_text(script, encoding="utf-8")

    project = out_dir / "project.fcproj"
    cmd = [cli_path(), "--save-as", str(project), "run", str(script_path), "--compact"]
    job.log("FilmCraft: assembling final video from selected clips")
    if narration:
        job.log(f"FilmCraft: narration track = {narration.name}")
    if music:
        job.log(f"FilmCraft: music bed = {music.name}")

    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=2400,
        )
    except subprocess.TimeoutExpired as exc:
        raise FilmCraftError("FilmCraft assembly timed out") from exc

    for line in (proc.stdout or "").splitlines():
        job.log(line[:300])
        try:
            row = json.loads(line)
            if not row.get("ok", True):
                raise FilmCraftError(f"FilmCraft command failed: {line[:400]}")
        except json.JSONDecodeError:
            pass
    if proc.returncode != 0:
        raise FilmCraftError(f"FilmCraft exited {proc.returncode}: {(proc.stderr or '')[-800:]}")

    if not out.exists() or out.stat().st_size < 1000:
        raise FilmCraftError("FilmCraft did not produce a usable output video")

    duration = 0.0
    try:
        info = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "format=duration", "-of", "json", str(out),
        ], text=True))
        duration = float(info.get("format", {}).get("duration", 0))
    except Exception:
        pass

    return {
        "job_id": job_id,
        "clip_ids": clip_ids,
        "file": str(out),
        "url": f"/api/media/{job_id}/assembly/{out.name}",
        "project": str(project),
        "script": str(script_path),
        "size_mb": round(out.stat().st_size / 1_048_576, 2),
        "duration": round(duration, 2),
        "vertical": vertical,
        "has_narration": bool(narration),
        "has_music": bool(music),
    }
