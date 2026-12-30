from __future__ import annotations

import json
import threading
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MEDIA_DIR = DATA_DIR / "media"
CONFIG_PATH = DATA_DIR / "config.json"

DEFAULTS = {
    "postiz": {
        "base_url": "https://api.postiz.com/public/v1",
        "api_key": "",
    },
    "clips": {
        "engine": "auto",  # auto | clipsai | local
        "hf_token": "",
        "min_length": 20,
        "max_length": 60,
        "max_clips": 8,
        "vertical": False,
        "speaker_aware_resize": False,
    },
    "download": {
        "quality": 720,
    },
    "stitch": {
        "api_key": "",
        "project_id": "",
    },
    "thumbnail": {
        "prompt": "",
        "style": "bold",
    },
    "voicestudio": {
        "base_url": "http://localhost:3900",
    },
    "motion": {
        "style": "bold",
        "vertical": False,
    },
    "filmcraft": {
        "cli_path": "",
    },
}

_LOCK = threading.Lock()


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def _merge(base: dict, incoming: dict) -> dict:
    result = deepcopy(base)
    for key, value in (incoming or {}).items():
        if key not in result:
            continue
        if isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load() -> dict:
    ensure_dirs()
    with _LOCK:
        if not CONFIG_PATH.exists():
            return deepcopy(DEFAULTS)
        try:
            stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return deepcopy(DEFAULTS)
    return _merge(DEFAULTS, stored)


def save(patch: dict) -> dict:
    current = load()
    updated = _merge(current, patch)
    with _LOCK:
        CONFIG_PATH.write_text(
            json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return updated


def public_config() -> dict:
    cfg = load()
    cfg["postiz"]["api_key"] = "•" * 12 if cfg["postiz"]["api_key"] else ""
    cfg["clips"]["hf_token"] = "•" * 12 if cfg["clips"]["hf_token"] else ""
    cfg["stitch"]["api_key"] = "•" * 12 if cfg["stitch"]["api_key"] else ""
    return cfg


def capabilities() -> dict:
    from .util import tool_available

    try:
        import clipsai  # noqa: F401

        clipsai_installed = True
    except Exception:
        clipsai_installed = False

    try:
        import curl_cffi  # noqa: F401

        curl_cffi_installed = True
    except Exception:
        curl_cffi_installed = False

    cineforge_dir = ROOT.parent / "cineforge" / "intelligence" / "tiktok_research"
    return {
        "ffmpeg": tool_available("ffmpeg"),
        "ffprobe": tool_available("ffprobe"),
        "ytdlp": tool_available("yt-dlp"),
        "curl_cffi": curl_cffi_installed,
        "api_anything": tool_available("npx"),
        "cineforge_intelligence": (cineforge_dir / "creators").is_dir(),
        "clipsai": clipsai_installed,
        "node": tool_available("node"),
        "stitch_sdk": (ROOT / "node_modules" / "@google" / "stitch-sdk").is_dir(),
        "hyperframes": tool_available("npx") and (ROOT / "node_modules" / "hyperframes").is_dir(),
        "gsap": (ROOT / "node_modules" / "gsap").is_dir(),
        "filmcraft": Path(r"C:\Program Files\ArtCraft\FilmCraft\filmcraft-cli.exe").exists()
        or tool_available("filmcraft-cli")
        or bool(load().get("filmcraft", {}).get("cli_path")),
    }

