from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config, engines, stitch
from .postiz import PostizClient, PostizError
from .util import fmt_time, run_command, sanitize_name


def _job_dir(job_id: str) -> Path:
    path = config.MEDIA_DIR / job_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _download(url: str, dest: Path, quality: int, log) -> Path:
    log(f"Downloading source video (max {quality}p)…")
    run_command(
        [
            "yt-dlp",
            "--no-playlist",
            "--no-progress",
            "--newline",
            "--merge-output-format",
            "mp4",
            "-f",
            f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best",
            "-o",
            str(dest / "source.%(ext)s"),
            url,
        ],
        log=log,
        timeout=3600,
    )
    candidates = sorted(dest.glob("source.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        raise RuntimeError("yt-dlp finished but no source file was found.")
    source = candidates[0]
    log(f"Downloaded {source.name} ({source.stat().st_size / 1024 / 1024:.1f} MB)")
    return source


def generate(job) -> dict:
    payload = job.payload
    url = payload["url"]
    dest = _job_dir(job.id)
    job.set(stage="Downloading source", progress=5)

    source = _download(url, dest, int(payload.get("quality", 720)), job.log)

    engine = payload.get("engine", "auto")
    has_clipsai = config.capabilities()["clipsai"]
    if engine == "auto":
        engine = "clipsai" if has_clipsai else "local"
    if engine == "clipsai" and not has_clipsai:
        raise RuntimeError(
            "Clips AI engine selected but clipsai is not installed. "
            "Install it with: pip install clipsai whisperx (see README), or choose Fast local."
        )
    job.log(f"Clip engine: {engine}")

    min_len = max(5, int(payload.get("min_length", 20)))
    max_len = min(600, max(min_len + 5, int(payload.get("max_length", 60))))
    max_clips = max(1, min(30, int(payload.get("max_clips", 8))))
    vertical = bool(payload.get("vertical", False))
    hf_token = payload.get("hf_token") or config.load()["clips"]["hf_token"]
    speaker_aware = bool(payload.get("speaker_aware", False))

    job.set(stage="Finding clips", progress=38)
    if engine == "clipsai":
        clips = engines.find_clips_clipsai(source, min_len, max_len, max_clips, job.log)
    else:
        clips = engines.find_clips_local(source, min_len, max_len, max_clips, job.log)

    source_title = payload.get("source_title") or sanitize_name(source.stem)
    results = []
    total = len(clips)
    for i, clip in enumerate(clips, start=1):
        job.set(stage=f"Rendering clip {i}/{total}", progress=45 + int(40 * (i - 1) / total))
        clip_id = f"clip_{i:02d}"
        out = dest / f"{clip_id}.mp4"
        thumb = dest / f"{clip_id}.jpg"
        job.log(
            f"Rendering {clip_id} [{fmt_time(clip['start'])} – {fmt_time(clip['end'])}]"
            + (" (9:16)" if vertical else "")
        )
        engines.trim_clip(
            source,
            out,
            clip["start"],
            clip["end"],
            vertical=vertical,
            hf_token=hf_token,
            speaker_aware=speaker_aware,
            log=job.log,
        )
        try:
            engines.make_thumbnail(out, thumb)
        except Exception as exc:
            job.log(f"Thumbnail skipped: {exc}")

        results.append(
            {
                "id": clip_id,
                "index": i,
                "start": round(float(clip["start"]), 2),
                "end": round(float(clip["end"]), 2),
                "duration": round(float(clip["end"]) - float(clip["start"]), 2),
                "transcript": clip.get("transcript", ""),
                "engine": engine,
                "file": str(out),
                "thumbnail": f"/api/media/{job.id}/{thumb.name}" if thumb.exists() else "",
                "url": f"/api/media/{job.id}/{out.name}",
                "size_mb": round(out.stat().st_size / 1024 / 1024, 2),
            }
        )

    summary = {
        "job_id": job.id,
        "source": {
            "url": url,
            "title": payload.get("source_title") or source_title,
            "filename": source.name,
        },
        "engine": engine,
        "vertical": vertical,
        "clips": results,
    }
    (dest / "clips.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    job.set(stage="Clips ready", progress=95)
    job.log(f"{len(results)} clip(s) ready at {dest}")
    return summary


def generate_thumbnail(job) -> dict:
    """Generate a 9:16 Stitch thumbnail for an existing clip and attach it to clips.json."""
    payload = job.payload
    job_id = payload["job_id"]
    clip_id = payload["clip_id"]
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        raise RuntimeError("A thumbnail prompt is required.")

    clips_file = config.MEDIA_DIR / job_id / "clips.json"
    if not clips_file.exists():
        raise RuntimeError(f"No clips found for job {job_id}.")
    data = json.loads(clips_file.read_text(encoding="utf-8"))
    clip = next((c for c in data["clips"] if c["id"] == clip_id), None)
    if not clip:
        raise RuntimeError(f"Clip {clip_id} not found in job {job_id}.")

    api_key = payload.get("api_key") or config.load()["stitch"]["api_key"]
    project_id = payload.get("project_id") or config.load()["stitch"]["project_id"]
    dest = config.MEDIA_DIR / job_id

    job.set(stage="Generating thumbnail with Google Stitch", progress=20)
    raw = dest / f"stitch_raw_{clip_id}.png"
    result = stitch.generate_image(prompt, raw, api_key, project_id, log=job.log)
    job.log(f"Stitch project {result.get('project_id', 'default')}, screen {result.get('screen_id', '')}")

    job.set(stage="Normalizing thumbnail to 9:16", progress=75)
    final = dest / f"thumb_{clip_id}.jpg"
    stitch.normalize_vertical(raw, final)

    clip["custom_thumbnail"] = f"/api/media/{job_id}/{final.name}"
    clip["custom_thumbnail_file"] = str(final)
    clip["thumbnail_prompt"] = prompt
    clips_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    job.set(stage="Thumbnail ready", progress=100)
    return {
        "job_id": job_id,
        "clip_id": clip_id,
        "thumbnail": clip["custom_thumbnail"],
        "project_id": result.get("project_id", ""),
    }


def prepare_openmotion(job) -> dict:
    """Upload selected clips so OpenMotion Cloud can import them by public HTTPS URL."""
    payload = job.payload
    job_id = payload["job_id"]
    clip_ids = set(payload.get("clip_ids") or [])
    if not clip_ids:
        raise RuntimeError("Select at least one clip to prepare.")

    clips_file = config.MEDIA_DIR / job_id / "clips.json"
    if not clips_file.exists():
        raise RuntimeError(f"No clips found for job {job_id}.")
    data = json.loads(clips_file.read_text(encoding="utf-8"))
    clips = [c for c in data["clips"] if c["id"] in clip_ids]
    if not clips:
        raise RuntimeError("None of the selected clips exist in this job.")

    job.set(stage="Uploading clips for OpenMotion", progress=15)
    client = PostizClient()
    assets = []
    for i, clip in enumerate(clips, start=1):
        job.set(stage=f"Uploading {clip['id']} ({i}/{len(clips)})", progress=15 + int(70 * i / len(clips)))
        media = client.upload(clip["file"], log=job.log)
        assets.append(
            {
                "clip_id": clip["id"],
                "name": f"{data['source']['title']} - clip {clip['index']}.mp4",
                "url": media["path"],
                "media_id": media["id"],
                "local_path": clip["file"],
                "thumbnail": clip.get("custom_thumbnail") or clip.get("thumbnail") or "",
            }
        )
        job.log(f"{clip['id']} -> {media['path']}")

    out = config.MEDIA_DIR / job_id / "openmotion_assets.json"
    out.write_text(json.dumps(assets, indent=2, ensure_ascii=False), encoding="utf-8")
    job.set(stage="Assets ready", progress=100)
    return {"job_id": job_id, "assets": assets}


SETTINGS = {
    "youtube": {
        "__type": "youtube",
        "type": "public",
        "selfDeclaredMadeForKids": "no",
    },
    "tiktok": {
        "__type": "tiktok",
        "privacy_level": "PUBLIC_TO_EVERYONE",
        "duet": True,
        "stitch": True,
        "comment": True,
        "autoAddMusic": "no",
        "brand_content_toggle": False,
        "brand_organic_toggle": False,
        "content_posting_method": "DIRECT_POST",
    },
    "instagram": {"__type": "instagram", "post_type": "post", "collaborators": []},
    "instagram-standalone": {
        "__type": "instagram-standalone",
        "post_type": "post",
        "collaborators": [],
    },
}


def _settings(identifier: str, title: str) -> dict:
    base = dict(SETTINGS.get(identifier, {"__type": identifier}))
    if identifier == "youtube":
        base["title"] = title[:100] if len(title) >= 2 else "Clip " + title
    if identifier == "tiktok":
        base["title"] = title[:90]
    return base


def _caption(template: str, clip: dict, source_title: str) -> str:
    replacements = {
        "{title}": source_title,
        "{source}": source_title,
        "{number}": str(clip["index"]),
        "{time}": fmt_time(clip["start"]),
    }
    text = template or ""
    for key, value in replacements.items():
        text = text.replace(key, value)
    return text.strip()


def publish(job) -> dict:
    payload = job.payload
    job_id = payload["job_id"]
    clip_ids = set(payload.get("clip_ids") or [])
    integration_ids = set(payload.get("integration_ids") or [])
    if not clip_ids:
        raise RuntimeError("Select at least one clip to publish.")
    if not integration_ids:
        raise RuntimeError("Select at least one Postiz channel to publish to.")

    clips_file = config.MEDIA_DIR / job_id / "clips.json"
    if not clips_file.exists():
        raise RuntimeError(f"No clips found for job {job_id}. Generate clips first.")
    data = json.loads(clips_file.read_text(encoding="utf-8"))
    clips = [c for c in data["clips"] if c["id"] in clip_ids]
    if not clips:
        raise RuntimeError("None of the selected clips exist in this job.")

    job.set(stage="Connecting to Postiz", progress=8)
    client = PostizClient()
    integrations = [i for i in client.integrations() if i["id"] in integration_ids]
    if not integrations:
        raise RuntimeError("None of the selected channels exist in Postiz.")

    mode = payload.get("mode", "now")
    if mode not in ("now", "schedule", "draft"):
        raise RuntimeError(f"Invalid publish mode: {mode}")
    date = payload.get("date") or datetime.now(timezone.utc).isoformat()
    if date.endswith("Z") is False and "+" not in date:
        date += "Z"

    caption_template = payload.get("caption", "")
    source_title = data["source"]["title"]
    results = []
    steps = len(clips) * (1 + len(integrations))

    for clip in clips:
        job.set(stage=f"Uploading {clip['id']}", progress=10 + int(45 / max(len(clips), 1)))
        media = client.upload(clip["file"], log=job.log)

        thumbnail_media = None
        if clip.get("custom_thumbnail_file"):
            try:
                thumbnail_media = client.upload(
                    clip["custom_thumbnail_file"], log=job.log, mime="image/jpeg"
                )
            except PostizError as exc:
                job.log(f"Thumbnail upload failed for {clip['id']}: {exc}")

        title = f"{source_title} – clip {clip['index']}"
        posts = []
        for integration in integrations:
            identifier = integration.get("identifier", "")
            settings = _settings(identifier, title)
            if thumbnail_media and identifier == "youtube":
                settings["thumbnail"] = {
                    "id": thumbnail_media["id"],
                    "path": thumbnail_media["path"],
                }
            if thumbnail_media and identifier == "tiktok":
                # Postiz exposes a cover frame timestamp for TikTok, not an arbitrary image.
                settings["thumbnailTimestamp"] = 1000
            posts.append(
                {
                    "integration": {"id": integration["id"]},
                    "value": [
                        {
                            "content": _caption(caption_template, clip, source_title),
                            "image": [{"id": media["id"], "path": media["path"]}],
                        }
                    ],
                    "settings": settings,
                }
            )

        job.set(stage=f"Creating posts for {clip['id']}", progress=60)
        try:
            created = client.create_posts(
                {
                    "type": mode,
                    "date": date,
                    "shortLink": False,
                    "tags": [],
                    "posts": posts,
                }
            )
            results.append(
                {
                    "clip_id": clip["id"],
                    "media_id": media["id"],
                    "channels": [i.get("name") or i.get("identifier") for i in integrations],
                    "response": created,
                    "status": "created",
                }
            )
            job.log(f"Created {mode} post for {clip['id']} on {len(integrations)} channel(s)")
        except PostizError as exc:
            results.append(
                {
                    "clip_id": clip["id"],
                    "media_id": media["id"],
                    "channels": [i.get("name") or i.get("identifier") for i in integrations],
                    "status": "error",
                    "error": str(exc),
                }
            )
            job.log(f"Post failed for {clip['id']}: {exc}")

    out = config.MEDIA_DIR / job_id / f"publish_{int(datetime.now().timestamp())}.json"
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    job.set(stage="Publishing complete", progress=98)
    return {"mode": mode, "results": results}
