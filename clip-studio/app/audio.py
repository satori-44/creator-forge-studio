"""Audio generation: local Kokoro TTS and the VoiceStudio REST/CLI bridge.

VoiceStudio exposes an OpenAI-compatible backend at http://localhost:3900.
Its curated Kokoro model is Apple-Silicon-only (mlx-audio), so on Windows this
module also runs Kokoro-82M locally through ONNX and downloads it into
VoiceStudio's Hugging Face cache for reuse.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import requests

from . import config
from .util import run_command

ROOT = config.ROOT
KOKORO_DIR = ROOT / "models" / "kokoro"
KOKORO_MODEL = KOKORO_DIR / "onnx" / "model_quantized.onnx"
KOKORO_VOICES_FILE = KOKORO_DIR / "voices-v1.0.bin"
KOKORO_VOICES_DIR = KOKORO_DIR / "voices"  # individual packs (reference only)
KOKORO_REPO = "onnx-community/Kokoro-82M-v1.0-ONNX"
HF_BASE = f"https://huggingface.co/{KOKORO_REPO}/resolve/main"

VOICESTUDIO_DEFAULT = "http://localhost:3900"

# Curated Kokoro preset voices (language prefix + name)
KOKORO_VOICE_NAMES = [
    "af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore",
    "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
    "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam", "am_michael",
    "am_onyx", "am_puck", "am_santa",
]

_MODEL_LOCK = threading.Lock()
_MODEL_CACHE: dict = {}


class AudioError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# VoiceStudio REST / CLI bridge
# ---------------------------------------------------------------------------

def vs_base_url() -> str:
    return (config.load().get("voicestudio", {}).get("base_url") or VOICESTUDIO_DEFAULT).rstrip("/")


def vs_health() -> dict:
    """Return {"running": bool, "detail": str} for the VoiceStudio backend."""
    try:
        r = requests.get(f"{vs_base_url()}/health", timeout=5)
        if r.ok:
            try:
                return {"running": True, "detail": r.json()}
            except ValueError:
                return {"running": True, "detail": r.text[:200]}
        return {"running": False, "detail": f"HTTP {r.status_code}"}
    except requests.RequestException as exc:
        return {"running": False, "detail": type(exc).__name__}


def vs_voices() -> list:
    """Discover saved voice profiles from the running VoiceStudio backend."""
    r = requests.get(f"{vs_base_url()}/v1/audio/voices", timeout=10)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("voices", "data", "items"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def vs_speak(text: str, out_path: str | Path, *, voice: str = "alloy",
             model: str = "tts-1", response_format: str = "wav",
             log=None) -> Path:
    """Generate speech through VoiceStudio's OpenAI-compatible /v1/audio/speech."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if log:
        log(f"VoiceStudio: synthesizing {len(text)} chars with voice={voice}")
    payload = {
        "model": model,
        "voice": voice,
        "input": text,
        "response_format": response_format,
    }
    try:
        r = requests.post(
            f"{vs_base_url()}/v1/audio/speech",
            json=payload,
            timeout=600,
        )
    except requests.RequestException as exc:
        raise AudioError(f"VoiceStudio request failed: {exc}") from exc
    if not r.ok:
        raise AudioError(f"VoiceStudio returned HTTP {r.status_code}: {r.text[:500]}")
    if r.content[:4] == b"{":
        raise AudioError(f"VoiceStudio returned JSON instead of audio: {r.text[:300]}")
    out.write_bytes(r.content)
    if log:
        log(f"VoiceStudio: saved {out.name} ({len(r.content)} bytes)")
    return out


def vs_cli_speak(text: str, out_path: str | Path, *, voice: str = "alloy", log=None) -> Path:
    """Generate speech through the installed `voicestudio speak` CLI."""
    exe = shutil.which("voicestudio")
    if not exe:
        raise AudioError("voicestudio CLI not found on PATH")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    args = [exe, "speak", text, "--voice", voice, "--output", str(out)]
    run_command(args, log=log, timeout=600)
    if not out.exists():
        raise AudioError("voicestudio CLI did not produce an output file")
    return out


# ---------------------------------------------------------------------------
# Local Kokoro TTS (ONNX) — works on Windows CPU
# ---------------------------------------------------------------------------

def kokoro_installed() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        return True
    except Exception:
        return False


def kokoro_model_ready() -> bool:
    return (
        KOKORO_MODEL.exists()
        and KOKORO_MODEL.stat().st_size > 1_000_000
        and KOKORO_VOICES_FILE.exists()
        and KOKORO_VOICES_FILE.stat().st_size > 1_000_000
    )


def kokoro_voices() -> list[str]:
    if not KOKORO_VOICES_FILE.exists():
        return []
    try:
        import numpy as np

        with np.load(KOKORO_VOICES_FILE, allow_pickle=True) as data:
            return sorted(data.files)
    except Exception:
        return []


def _kokoro_pipeline():
    with _MODEL_LOCK:
        if "pipeline" in _MODEL_CACHE:
            return _MODEL_CACHE["pipeline"]
        if not kokoro_installed():
            raise AudioError("kokoro-onnx is not installed")
        if not kokoro_model_ready():
            raise AudioError("Kokoro model files are not downloaded yet")
        try:
            from kokoro_onnx import Kokoro
            pipe = Kokoro(
                model_path=str(KOKORO_MODEL),
                voices_path=str(KOKORO_VOICES_FILE),
            )
        except Exception as exc:
            raise AudioError(f"Could not load Kokoro model: {exc}") from exc
        _MODEL_CACHE["pipeline"] = pipe
        return pipe


def kokoro_speak(text: str, out_path: str | Path, *, voice: str = "af_heart",
                 speed: float = 1.0, lang: str = "en-us", log=None) -> Path:
    """Generate speech locally with Kokoro-82M and write a WAV file."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    available = kokoro_voices()
    if voice not in available:
        raise AudioError(f"Kokoro voice '{voice}' not installed. Available: {', '.join(available)}")
    pipe = _kokoro_pipeline()
    if log:
        log(f"Kokoro: synthesizing {len(text)} chars with voice={voice}")
    try:
        samples, sample_rate = pipe.create(text, voice=voice, speed=speed, lang=lang)
    except Exception as exc:
        raise AudioError(f"Kokoro synthesis failed: {exc}") from exc
    import soundfile as sf

    sf.write(str(out), samples, sample_rate)
    if log:
        log(f"Kokoro: saved {out.name} ({out.stat().st_size} bytes, {sample_rate} Hz)")
    return out


def generate_speech(text: str, out_path: str | Path, *, provider: str = "auto",
                    voice: str = "", model: str = "tts-1", log=None, **kwargs) -> dict:
    """Unified speech generation with provider fallback.

    provider: auto | kokoro | voicestudio | voicestudio-cli
    """
    provider = (provider or "auto").lower()
    kokoro_kwargs = {k: v for k, v in kwargs.items() if k in ("speed", "lang")}
    vs_kwargs = {k: v for k, v in kwargs.items() if k in ("response_format",)}

    if provider == "kokoro":
        return {"provider": "kokoro", "file": str(kokoro_speak(text, out_path, voice=voice or "af_heart", log=log, **kokoro_kwargs))}
    if provider == "voicestudio":
        return {"provider": "voicestudio", "file": str(vs_speak(text, out_path, voice=voice or "alloy", model=model, log=log, **vs_kwargs))}
    if provider == "voicestudio-cli":
        return {"provider": "voicestudio-cli", "file": str(vs_cli_speak(text, out_path, voice=voice or "alloy", log=log))}

    # auto: prefer a running VoiceStudio backend, fall back to local Kokoro
    health = vs_health()
    if health["running"]:
        try:
            return {"provider": "voicestudio", "file": str(vs_speak(text, out_path, voice=voice or "alloy", model=model, log=log, **vs_kwargs))}
        except AudioError as exc:
            if log:
                log(f"VoiceStudio failed ({exc}); falling back to local Kokoro")
    return {"provider": "kokoro", "file": str(kokoro_speak(text, out_path, voice=voice or "af_heart", log=log, **kokoro_kwargs))}


# ---------------------------------------------------------------------------
# Kokoro download into VoiceStudio's HF cache
# ---------------------------------------------------------------------------

def install_into_voicestudio_cache(log=None) -> dict:
    """Copy the downloaded Kokoro ONNX files into VoiceStudio's HF cache.

    VoiceStudio stores models under %LOCALAPPDATA%/OmniVoice/hf_cache using the
    Hugging Face `models--owner--name/snapshots/<sha>/...` layout. We place the
    weights there so both VoiceStudio and the local Kokoro engine can use them.
    """
    if not kokoro_model_ready():
        raise AudioError("Kokoro weights are not downloaded yet")
    local_app = os.environ.get("LOCALAPPDATA")
    if not local_app:
        raise AudioError("LOCALAPPDATA is not set")
    cache = Path(local_app) / "OmniVoice" / "hf_cache"
    snapshot = cache / f"models--{KOKORO_REPO.replace('/', '--')}" / "snapshots" / "main"
    snapshot.mkdir(parents=True, exist_ok=True)
    copied = []
    for rel in ("config.json", "tokenizer.json", "tokenizer_config.json",
                "onnx/model_quantized.onnx", "voices-v1.0.bin"):
        src = KOKORO_DIR / rel
        if src.exists():
            dst = snapshot / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            copied.append(str(dst))
    if log:
        log(f"Copied {len(copied)} Kokoro files into VoiceStudio cache: {snapshot}")
    return {"snapshot": str(snapshot), "files": copied}


def kokoro_status() -> dict:
    return {
        "python_package": kokoro_installed(),
        "model_downloaded": kokoro_model_ready(),
        "model_path": str(KOKORO_MODEL),
        "voices": kokoro_voices(),
        "voicestudio": vs_health(),
        "voicestudio_base_url": vs_base_url(),
    }
