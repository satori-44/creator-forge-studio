"""HyperFrames + GSAP motion-graphics rendering bridge.

Builds a HyperFrames composition (HTML with data-* timeline attributes plus a
GSAP timeline) from a source clip, then renders it to MP4 with the local
`hyperframes` CLI. This turns a clipped video into a designed short-form
motion-graphics video with animated titles and captions.
"""
from __future__ import annotations

import html
import json
import os
import shutil
from pathlib import Path

from . import config
from .util import run_command, tool_available

ROOT = config.ROOT
MOTION_DIR = config.MEDIA_DIR / "motion"

STYLES = {
    "bold": {"accent": "#ff3b6b", "ground": "#0b0b12", "font": "Impact, 'Arial Black', sans-serif"},
    "neon": {"accent": "#00e5ff", "ground": "#05060d", "font": "'Arial Black', sans-serif"},
    "minimal": {"accent": "#ffffff", "ground": "#111111", "font": "'Helvetica Neue', Arial, sans-serif"},
    "sunset": {"accent": "#ffb347", "ground": "#1a0b1c", "font": "Impact, sans-serif"},
}


class MotionError(RuntimeError):
    pass


def hyperframes_available() -> bool:
    """Return True when the local hyperframes CLI is usable."""
    try:
        result = shutil.which("hyperframes")
        if result:
            return True
        return (ROOT / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")).exists()
    except Exception:
        return False


def _npx_cmd() -> list[str]:
    """Return the local HyperFrames command, avoiding npx/PATH issues."""
    local = ROOT / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")
    if local.exists():
        return [str(local)]
    return ["npx", "--prefix", str(ROOT), "hyperframes"]


def _composition_html(title: str, subtitle: str, duration: float, style: str,
                      vertical: bool, media_name: str) -> str:
    pal = STYLES.get(style, STYLES["bold"])
    w, h = (1080, 1920) if vertical else (1920, 1080)
    fs_title = 118 if vertical else 132
    escaped_title = html.escape(title or "Your title")
    escaped_sub = html.escape(subtitle or "")
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={w}, height={h}" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      :root {{ --ground: {pal['ground']}; --ink: #ffffff; --accent: {pal['accent']}; --font-display: {pal['font']}; }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: {w}px; height: {h}px; overflow: hidden; background: var(--ground); }}
      #root {{ width: 100%; height: 100%; position: relative; font-family: var(--font-display); }}
      #video {{ width: 100%; height: 100%; object-fit: cover; }}
      #shade {{ position: absolute; inset: 0; background: linear-gradient(180deg, rgba(0,0,0,.15) 0%, rgba(0,0,0,.15) 55%, rgba(0,0,0,.85) 100%); }}
      #copy {{ position: absolute; left: 6%; right: 6%; bottom: 10%; text-align: center; }}
      #title {{ color: var(--ink); font-size: {fs_title}px; font-weight: 900; letter-spacing: -0.03em; line-height: 1.02; text-shadow: 0 8px 40px rgba(0,0,0,.7); }}
      #subtitle {{ color: var(--accent); font-size: {fs_title // 3}px; font-weight: 700; margin-top: 18px; text-transform: uppercase; letter-spacing: .12em; }}
      #bar {{ position: absolute; left: 0; top: 0; width: 100%; height: 14px; background: var(--accent); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="{w}" data-height="{h}">
      <video id="video" class="clip" src="{html.escape(media_name)}" data-start="0" data-duration="{duration}" data-track-index="0" muted playsinline></video>
      <div id="shade" class="clip" data-start="0" data-duration="{duration}" data-track-index="1"></div>
      <div id="bar" class="clip" data-start="0" data-duration="{duration}" data-track-index="2"></div>
      <div id="copy" class="clip" data-start="0.3" data-duration="{max(duration - 0.6, 1)}" data-track-index="3">
        <h1 id="title">{escaped_title}</h1>
        <div id="subtitle">{escaped_sub}</div>
      </div>
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#bar", {{ scaleX: 0 }}, {{ scaleX: 1, duration: 0.35, ease: "power3.out" }}, 0);
      tl.fromTo("#title", {{ opacity: 0, y: 80, scale: 0.92 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.45, ease: "power4.out" }}, 0.2);
      tl.fromTo("#subtitle", {{ opacity: 0, y: 30 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }}, 0.5);
      tl.to("#copy", {{ opacity: 0, y: -40, duration: 0.4, ease: "power2.in" }}, "{max(duration - 0.7, 1)}");
      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""


def render_motion(job: object) -> dict:
    """Render a motion-graphics version of a clip. Expects a Job-like object."""
    payload = job.payload
    job_id = payload["job_id"]
    clip_id = payload["clip_id"]
    title = payload.get("title") or "Untitled"
    subtitle = payload.get("subtitle") or ""
    style = payload.get("style") or "bold"
    vertical = bool(payload.get("vertical", False))

    clips_path = config.MEDIA_DIR / job_id / "clips.json"
    if not clips_path.exists():
        raise MotionError(f"No clips found for job {job_id}")
    data = json.loads(clips_path.read_text(encoding="utf-8"))
    clip = next((c for c in data.get("clips", []) if c["id"] == clip_id), None)
    if not clip:
        raise MotionError(f"Clip {clip_id} not found")
    source = Path(clip["file"])
    if not source.exists():
        raise MotionError(f"Clip file missing: {source}")

    if not hyperframes_available():
        raise MotionError("HyperFrames CLI is not installed")

    project = config.MEDIA_DIR / job_id / "motion" / clip_id
    if project.exists():
        shutil.rmtree(project)
    project.mkdir(parents=True, exist_ok=True)
    assets = project / "assets"
    assets.mkdir(exist_ok=True)
    media = assets / source.name
    shutil.copyfile(source, media)

    duration = float(clip.get("duration") or 10)
    (project / "hyperframes.json").write_text(json.dumps({
        "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
        "registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",
        "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
        "media": {"autoProxy": True},
    }, indent=2), encoding="utf-8")
    (project / "index.html").write_text(
        _composition_html(title, subtitle, duration, style, vertical, f"assets/{source.name}"),
        encoding="utf-8",
    )
    (project / "package.json").write_text(json.dumps({
        "name": f"motion-{clip_id}", "private": True, "type": "module",
    }, indent=2), encoding="utf-8")

    out = config.MEDIA_DIR / job_id / "motion" / f"{clip_id}_{style}.mp4"
    cmd = _npx_cmd() + [
        "render",
        str(project),
        "--output", str(out),
        "--format", "mp4",
        "--quality", "draft",
    ]
    job.log("Rendering motion graphics with HyperFrames + GSAP")
    run_command(cmd, log=job.log, timeout=1800)

    if not out.exists():
        raise MotionError("HyperFrames did not produce an output video")
    rel = f"/api/media/{job_id}/motion/{out.name}"
    return {
        "job_id": job_id,
        "clip_id": clip_id,
        "file": str(out),
        "url": rel,
        "title": title,
        "style": style,
        "vertical": vertical,
        "size_mb": round(out.stat().st_size / 1_048_576, 2),
    }
