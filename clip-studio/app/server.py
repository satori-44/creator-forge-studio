from __future__ import annotations

import json
import os
import re
import subprocess
import shutil
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import audio, config, filmcraft, intelligence, motion, pipeline, stitch, studio_engine
from .jobs import manager
from .postiz import PostizClient, PostizError
from .stitch import StitchError

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"

app = FastAPI(title="Creator Forge Unified Studio API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(intelligence.router)
app.include_router(studio_engine.router)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


class ScultaEval(BaseModel):
    script: str


class EffectCraftRender(BaseModel):
    project: str
    composition: str = "Main"
    output_name: str = "effectcraft-render.mp4"


class ConfigPatch(BaseModel):
    patch: dict


class PostizTest(BaseModel):
    base_url: str | None = None
    api_key: str | None = None


class VideoInfo(BaseModel):
    url: str


class GenerateRequest(BaseModel):
    url: str
    source_title: str | None = None
    engine: str = "auto"
    min_length: int = 20
    max_length: int = 60
    max_clips: int = 8
    quality: int = 720
    vertical: bool = False
    speaker_aware: bool = False
    hf_token: str | None = None


class PublishRequest(BaseModel):
    job_id: str
    clip_ids: list[str]
    integration_ids: list[str]
    caption: str = ""
    mode: str = "now"
    date: str | None = None


class StitchTest(BaseModel):
    api_key: str | None = None


class ThumbnailRequest(BaseModel):
    job_id: str
    clip_id: str
    prompt: str
    api_key: str | None = None
    project_id: str | None = None


class OpenMotionRequest(BaseModel):
    job_id: str
    clip_ids: list[str]


class VoiceStudioTest(BaseModel):
    base_url: str | None = None


class SpeechRequest(BaseModel):
    text: str
    out_name: str = "narration.wav"
    provider: str = "auto"   # auto | kokoro | voicestudio | voicestudio-cli
    voice: str = ""
    speed: float = 1.0
    lang: str = "en-us"
    model: str = "tts-1"


class MotionRequest(BaseModel):
    job_id: str
    clip_id: str
    title: str = ""
    subtitle: str = ""
    style: str = "bold"
    vertical: bool = False


class AssemblyRequest(BaseModel):
    job_id: str
    clip_ids: list[str]
    title: str = ""
    narration_url: str = ""   # /api/media/audio/<file> from speech panel
    music_url: str = ""
    vertical: bool = False
    fps: float = 30.0
    transitions: bool = False
    music_volume_db: float = -12.0
    out_name: str = "final_cut.mp4"


class FilmCraftTest(BaseModel):
    cli_path: str | None = None


def _validate_url(url: str) -> str:
    url = (url or "").strip()
    if not re.match(r"^https?://", url):
        raise HTTPException(400, "Provide a full http(s) video URL.")
    return url


@app.get("/")
def index():
    return FileResponse(str(STATIC / "index.html"))


@app.get("/studio-pipeline")
def studio_pipeline():
    return FileResponse(str(STATIC / "pipeline.html"))


@app.get("/api/pipeline/tools")
def pipeline_tools():
    effectcraft = shutil.which("effectcraft-cli") or shutil.which("effectcraft-cli.exe")
    if not effectcraft:
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ArtCraft" / "EffectCraft" / "effectcraft-cli.exe",
            Path(os.environ.get("ProgramFiles", "C:\\Program Files")) / "ArtCraft" / "EffectCraft" / "effectcraft-cli.exe",
        ]
        effectcraft = next((str(path) for path in candidates if path.is_file()), None)
    return {"rea_video": bool(shutil.which("rea-video")), "sculta": bool(shutil.which("sculta-3d") or shutil.which("sculta")), "effectcraft": bool(effectcraft)}


def _effectcraft_cli() -> str | None:
    executable = shutil.which("effectcraft-cli") or shutil.which("effectcraft-cli.exe")
    if executable:
        return executable
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "ArtCraft" / "EffectCraft" / "effectcraft-cli.exe",
        Path(os.environ.get("ProgramFiles", "C:\\Program Files")) / "ArtCraft" / "EffectCraft" / "effectcraft-cli.exe",
    ]
    return next((str(path) for path in candidates if path.is_file()), None)


@app.post("/api/pipeline/effectcraft")
def render_effectcraft(body: EffectCraftRender):
    executable = _effectcraft_cli()
    if not executable:
        raise HTTPException(503, "EffectCraft CLI is not installed. Install EffectCraft from the official release, then refresh Pipeline Studio.")
    if not body.project.strip() or len(body.project) > 2_000_000:
        raise HTTPException(400, "Provide an EffectCraft .ecproj project under 2 MB.")
    if not re.fullmatch(r"[A-Za-z0-9 _.-]{1,80}", body.composition):
        raise HTTPException(400, "Composition name may contain letters, numbers, spaces, dots, underscores, and hyphens.")
    output_name = Path(body.output_name).name
    if not re.fullmatch(r"[A-Za-z0-9 _.-]{1,100}\.mp4", output_name, re.IGNORECASE):
        raise HTTPException(400, "Output name must be a simple .mp4 filename.")
    try:
        project_data = json.loads(body.project)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "The selected file is not valid EffectCraft project JSON.") from exc
    if not isinstance(project_data, dict):
        raise HTTPException(400, "The selected file is not a valid EffectCraft project.")
    run_id = uuid.uuid4().hex[:12]
    out_dir = config.DATA_DIR / "studio_pipeline" / "effectcraft" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    project_path = out_dir / "project.ecproj"
    output_path = out_dir / output_name
    project_path.write_text(json.dumps(project_data, ensure_ascii=False), encoding="utf-8")
    try:
        result = subprocess.run([executable, "render", "--comp", body.composition, "--out", str(output_path), str(project_path)], capture_output=True, text=True, timeout=1800, cwd=str(out_dir))
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "EffectCraft render exceeded the 30-minute limit.") from exc
    if result.returncode != 0 or not output_path.is_file():
        raise HTTPException(422, (result.stderr or result.stdout or "EffectCraft render failed or produced no MP4.")[-4000:])
    return {"ok": True, "job_id": run_id, "summary": (result.stdout or "EffectCraft render complete.")[-3000:], "video_url": f"/api/pipeline/artifact/effectcraft/{run_id}/{output_name}"}


@app.post("/api/pipeline/rea-video")
def run_rea_video(upload: UploadFile = File(...), lang: str = Form("en")):
    executable = shutil.which("rea-video")
    if not executable:
        raise HTTPException(503, "rea-video is not installed. Follow the setup instructions shown in Pipeline Studio.")
    suffix = Path(upload.filename or "reference.mp4").suffix.lower()
    if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}:
        raise HTTPException(400, "Choose a supported video file (MP4, MOV, MKV, WebM, AVI, M4V, or MPEG).")
    lang = lang if lang in {"en", "zh", "ja", "ko", "es", "fr", "pt", "de", "ru", "vi", "bn"} else "en"
    run_id = uuid.uuid4().hex[:12]
    out_dir = config.DATA_DIR / "studio_pipeline" / "rea_video" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    source = out_dir / ("reference" + suffix)
    total = 0
    with source.open("wb") as target:
        while chunk := upload.file.read(1024 * 1024):
            total += len(chunk)
            if total > 2 * 1024 * 1024 * 1024:
                target.close()
                source.unlink(missing_ok=True)
                raise HTTPException(413, "Reference video exceeds the 2 GB limit.")
            target.write(chunk)
    try:
        result = subprocess.run([executable, "decompose", str(source), "-o", str(out_dir / "analysis"), "--lang", lang], capture_output=True, text=True, timeout=7200, cwd=str(out_dir))
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "rea-video analysis exceeded the two-hour limit.") from exc
    if result.returncode != 0:
        raise HTTPException(500, (result.stderr or result.stdout or "rea-video failed.")[-4000:])
    report = out_dir / "analysis" / "report.html"
    video_md = out_dir / "analysis" / "VIDEO.md"
    if not report.exists():
        raise HTTPException(500, "rea-video finished without report.html.")
    return {"ok": True, "job_id": run_id, "summary": (result.stdout or "Analysis complete.")[-4000:], "report_url": f"/api/pipeline/artifact/rea/{run_id}/report.html", "video_md_url": f"/api/pipeline/artifact/rea/{run_id}/VIDEO.md" if video_md.exists() else None}


@app.post("/api/pipeline/sculta")
def run_sculta(body: ScultaEval):
    executable = shutil.which("sculta-3d") or shutil.which("sculta")
    if not executable:
        raise HTTPException(503, "Sculta CLI is not installed. Follow the setup instructions shown in Pipeline Studio.")
    if not body.script.strip() or len(body.script) > 50000:
        raise HTTPException(400, "Enter a Sculta-Pipe script under 50,000 characters.")
    run_id = uuid.uuid4().hex[:12]
    out_dir = config.DATA_DIR / "studio_pipeline" / "sculta" / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    script_path = out_dir / "model.sculta"
    script_path.write_text(body.script, encoding="utf-8")
    try:
        command = [executable, "eval", "--strict", "--unit", "mm", "--out", str(out_dir / "model.glb"), "--render", str(out_dir / "preview.png"), "--draw", str(out_dir / "blueprint.svg"), str(script_path)]
        use_windows_shell = os.name == "nt" and Path(executable).suffix.lower() in {".cmd", ".bat"}
        result = subprocess.run(subprocess.list2cmdline(command) if use_windows_shell else command, shell=use_windows_shell, capture_output=True, text=True, timeout=180, cwd=str(out_dir))
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Sculta evaluation exceeded the three-minute limit.") from exc
    if result.returncode != 0:
        raise HTTPException(422, (result.stderr or result.stdout or "Sculta evaluation failed.")[-4000:])
    base = f"/api/pipeline/artifact/sculta/{run_id}"
    return {"ok": True, "job_id": run_id, "summary": (result.stdout or "Model created and passed strict evaluation.")[-3000:], "glb_url": f"{base}/model.glb", "preview_url": f"{base}/preview.png", "blueprint_url": f"{base}/blueprint.svg"}


@app.get("/api/pipeline/artifact/{kind}/{run_id}/{filename:path}")
def pipeline_artifact(kind: str, run_id: str, filename: str):
    if kind not in {"rea", "sculta", "effectcraft"} or not re.fullmatch(r"[a-f0-9]{12}", run_id) or not filename:
        raise HTTPException(400, "Invalid pipeline artifact path.")
    folder = {"rea": "rea_video", "sculta": "sculta", "effectcraft": "effectcraft"}[kind]
    subfolder = "analysis" if kind == "rea" else ""
    base_path = (config.DATA_DIR / "studio_pipeline" / folder / run_id / subfolder).resolve()
    path = (base_path / filename).resolve()
    if not path.is_relative_to(base_path) or not path.is_file():
        raise HTTPException(404, "Pipeline artifact not found.")
    suffix = path.suffix.lower()
    media_type = "text/html" if suffix == ".html" else "text/markdown" if suffix == ".md" else "image/png" if suffix == ".png" else "image/jpeg" if suffix in {".jpg", ".jpeg"} else "image/svg+xml" if suffix == ".svg" else "model/gltf-binary" if suffix == ".glb" else "application/octet-stream"
    return FileResponse(str(path), media_type=media_type, filename=path.name if suffix == ".glb" else None)


@app.get("/api/health")
def health():
    return {"ok": True, "capabilities": config.capabilities()}


@app.get("/api/config")
def get_config():
    return {**config.public_config(), "capabilities": config.capabilities()}


@app.post("/api/config")
def update_config(body: ConfigPatch):
    config.save(body.patch)
    return get_config()


@app.post("/api/config/test-postiz")
def test_postiz(body: PostizTest):
    try:
        client = PostizClient(base_url=body.base_url, api_key=body.api_key)
        integrations = client.integrations()
        return {
            "ok": True,
            "base_url": client.base_url,
            "count": len(integrations),
            "channels": [
                {
                    "id": i.get("id"),
                    "name": i.get("name"),
                    "identifier": i.get("identifier"),
                }
                for i in integrations[:8]
            ],
        }
    except PostizError as exc:
        return {"ok": False, "error": str(exc)}


@app.post("/api/config/test-stitch")
def test_stitch(body: StitchTest):
    api_key = body.api_key or config.load()["stitch"]["api_key"]
    try:
        projects = stitch.list_projects(api_key)
        return {"ok": True, "count": len(projects), "projects": projects[:10]}
    except StitchError as exc:
        return {"ok": False, "error": str(exc)}


@app.get("/api/audio/status")
def audio_status():
    return audio.kokoro_status()


@app.get("/api/audio/files")
def audio_files():
    folder = config.MEDIA_DIR / "audio"
    if not folder.exists():
        return {"files": []}
    files = sorted(
        [p.name for p in folder.iterdir() if p.suffix.lower() in (".wav", ".mp3", ".m4a", ".aac", ".flac")],
        key=lambda n: (folder / n).stat().st_mtime,
        reverse=True,
    )
    return {"files": files[:50]}


@app.post("/api/config/test-voicestudio")
def test_voicestudio(body: VoiceStudioTest):
    if body.base_url:
        config.save({"voicestudio": {"base_url": body.base_url}})
    health = audio.vs_health()
    result = {"ok": health["running"], "detail": health["detail"], "base_url": audio.vs_base_url()}
    if health["running"]:
        try:
            result["voices"] = audio.vs_voices()[:20]
        except Exception as exc:
            result["voices_error"] = str(exc)
    return result


@app.get("/api/audio/kokoro/download-status")
def kokoro_download_status():
    return {
        "model_ready": audio.kokoro_model_ready(),
        "model_bytes": audio.KOKORO_MODEL.stat().st_size if audio.KOKORO_MODEL.exists() else 0,
        "expected_bytes": 92361116,
        "voices": audio.kokoro_voices(),
    }


@app.post("/api/audio/kokoro/install-into-voicestudio")
def kokoro_install_voicestudio():
    try:
        return {"ok": True, **audio.install_into_voicestudio_cache()}
    except audio.AudioError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/audio/speech")
def generate_speech(body: SpeechRequest):
    out = config.MEDIA_DIR / "audio" / body.out_name
    try:
        result = audio.generate_speech(
            body.text,
            out,
            provider=body.provider,
            voice=body.voice,
            speed=body.speed,
            lang=body.lang,
            model=body.model,
        )
    except audio.AudioError as exc:
        raise HTTPException(400, str(exc)) from exc
    filename = Path(result["file"]).name
    return {
        "ok": True,
        "provider": result["provider"],
        "url": f"/api/media/audio/{filename}",
        "file": filename,
    }


@app.post("/api/motion/render")
def start_motion(body: MotionRequest):
    job = manager.create(
        "motion",
        body.model_dump(),
        motion.render_motion,
    )
    return {"ok": True, "job_id": job.id}


@app.get("/api/filmcraft/status")
def filmcraft_status():
    try:
        return {"ok": True, "available": filmcraft.available(), "version": filmcraft.version(), "cli_path": filmcraft.cli_path()}
    except filmcraft.FilmCraftError as exc:
        return {"ok": False, "error": str(exc)}


@app.post("/api/config/test-filmcraft")
def test_filmcraft(body: FilmCraftTest):
    if body.cli_path:
        config.save({"filmcraft": {"cli_path": body.cli_path}})
    try:
        return {"ok": True, "available": filmcraft.available(), "version": filmcraft.version(), "cli_path": filmcraft.cli_path()}
    except filmcraft.FilmCraftError as exc:
        return {"ok": False, "error": str(exc)}


@app.post("/api/filmcraft/assemble")
def start_assembly(body: AssemblyRequest):
    if not filmcraft.available():
        raise HTTPException(400, "FilmCraft CLI is not installed — set its path in Connections")
    job = manager.create("assembly", body.model_dump(), filmcraft.assemble)
    return {"ok": True, "job_id": job.id}


@app.get("/api/postiz/integrations")
def list_integrations():
    try:
        return {"ok": True, "channels": PostizClient().integrations()}
    except PostizError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/video/info")
def video_info(body: VideoInfo):
    url = _validate_url(body.url)
    try:
        proc = subprocess.run(
            [
                "yt-dlp",
                "--skip-download",
                "--dump-single-json",
                "--no-warnings",
                "--no-playlist",
                url,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "yt-dlp timed out while reading video info.") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[-800:]
        raise HTTPException(400, f"Could not read video info: {detail}")
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise HTTPException(400, "yt-dlp returned unexpected output.") from exc
    return {
        "id": info.get("id"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "url": url,
    }


@app.post("/api/jobs/generate")
def start_generation(body: GenerateRequest):
    url = _validate_url(body.url)
    payload = body.model_dump()
    payload["url"] = url
    job = manager.create("generate", payload, pipeline.generate)
    return {"job_id": job.id, "status": job.status}


@app.get("/api/clips/{job_id}")
def get_clips(job_id: str):
    if not re.fullmatch(r"[a-f0-9]{12}", job_id):
        raise HTTPException(400, "Invalid job id.")
    path = config.MEDIA_DIR / job_id / "clips.json"
    if not path.is_file():
        raise HTTPException(404, "No clips found for this job.")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/api/thumbnails/generate")
def start_thumbnail(body: ThumbnailRequest):
    payload = body.model_dump()
    job = manager.create("thumbnail", payload, pipeline.generate_thumbnail)
    return {"job_id": job.id, "status": job.status}


@app.post("/api/openmotion/prepare")
def prepare_openmotion(body: OpenMotionRequest):
    job = manager.create("openmotion", body.model_dump(), pipeline.prepare_openmotion)
    return {"job_id": job.id, "status": job.status}


@app.post("/api/publish")
def start_publish(body: PublishRequest):
    job = manager.create("publish", body.model_dump(), pipeline.publish)
    return {"job_id": job.id, "status": job.status}


@app.get("/api/jobs")
def list_jobs():
    return {"jobs": manager.list()}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = manager.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job.")
    return job.snapshot()


@app.get("/api/media/{job_id}/{filename}")
def media_file(job_id: str, filename: str):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", filename) or not re.fullmatch(r"[a-f0-9]{12}|audio", job_id):
        raise HTTPException(400, "Invalid media path.")
    path = config.MEDIA_DIR / job_id / filename
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    suffix = filename.lower().rsplit(".", 1)[-1]
    media_type = {
        "mp4": "video/mp4", "webm": "video/webm", "jpg": "image/jpeg",
        "jpeg": "image/jpeg", "png": "image/png", "wav": "audio/wav",
        "mp3": "audio/mpeg", "m4a": "audio/mp4",
    }.get(suffix, "application/octet-stream")
    return FileResponse(str(path), media_type=media_type)


@app.get("/api/media/{job_id}/motion/{filename}")
def motion_media(job_id: str, filename: str):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", filename) or not re.fullmatch(r"[a-f0-9]{12}", job_id):
        raise HTTPException(400, "Invalid media path.")
    path = config.MEDIA_DIR / job_id / "motion" / filename
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(str(path), media_type="video/mp4")


@app.get("/api/media/{job_id}/assembly/{filename}")
def assembly_media(job_id: str, filename: str):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", filename) or not re.fullmatch(r"[a-f0-9]{12}", job_id):
        raise HTTPException(400, "Invalid media path.")
    path = config.MEDIA_DIR / job_id / "assembly" / filename
    if not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(str(path), media_type="video/mp4")
