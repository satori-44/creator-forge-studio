from __future__ import annotations

import json
import os
from pathlib import Path

from . import config
from .util import run_command

BRIDGE = config.ROOT / "stitch_bridge.mjs"


class StitchError(RuntimeError):
    pass


def _bridge(args: list[str], api_key: str, log=None, timeout: int = 900) -> dict:
    caps = config.capabilities()
    if not caps["node"] or not caps["stitch_sdk"]:
        raise StitchError(
            "Stitch bridge unavailable. Install Node.js and run `npm install` in the project folder."
        )
    if not api_key:
        raise StitchError("No Stitch API key configured. Add it in Connections, then save.")

    env = os.environ.copy()
    env["STITCH_API_KEY"] = api_key
    output = run_command(
        ["node", str(BRIDGE), *args], log=log, timeout=timeout, env=env
    ).stdout
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    for line in reversed(lines):
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if payload.get("ok"):
            return payload
        raise StitchError(payload.get("error", "Stitch request failed."))
    raise StitchError(f"Stitch bridge returned no JSON result: {output[-500:]}")


def list_projects(api_key: str) -> list[dict]:
    return _bridge(["list"], api_key, timeout=180).get("projects", [])


def generate_image(
    prompt: str, output_path: Path, api_key: str, project_id: str = "", log=None
) -> dict:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    args = ["generate", prompt, str(output_path)]
    if project_id:
        args.append(project_id)
    return _bridge(args, api_key, log=log)


def normalize_vertical(source: Path, target: Path) -> None:
    """Crop any generated screenshot into a clean 1080x1920 vertical thumbnail."""
    run_command(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "-q:v",
            "2",
            str(target),
        ],
        timeout=180,
    )
