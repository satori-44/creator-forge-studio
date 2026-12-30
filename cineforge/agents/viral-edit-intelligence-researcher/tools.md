# Tooling & Provider Interfaces

All tools must be invoked through replaceable provider adapters under `cineforge/engine/`.

| Layer | Component | Adapter Path | Role & Constraints |
|---|---|---|---|
| Discovery & Metadata | API Anything | `cineforge/engine/acquisition/api_anything/` | Public TikTok profile and individual-video read operations; validate any learned read-only operation; respect rate limits. |
| Discovery & Metadata | TikTok Providers | `cineforge/engine/acquisition/tiktok/` | Provider chain: Official TikTok Research API (when eligible/approved), authorized Business API (owned accounts), verified third-party providers, and manual submission fallback. |
| Audience Feedback | Comment Providers | `cineforge/engine/acquisition/comments/` | Paginated comment acquisition via Research API, Business API, authorized providers, or user exports; strips PII before storage. |
| Media Acquisition | yt-dlp | `cineforge/engine/acquisition/ytdlp/` | Authorized download into isolated reference directory with SHA-256 verification and provenance logging; never bypasses DRM or access controls. |
| Contextual Understanding | VideoRAG | `cineforge/engine/reference_analysis/videorag/` | Contextual segments (~30s), rough/fine sampling, transcript & visual graph retrieval; blocks non-commercial ImageBind in commercial mode. |
| Shot & Frame Analysis | PySceneDetect + FFmpeg | `cineforge/engine/reference_analysis/shot_detection/` & `frame_extraction/` | Frame-accurate shot boundaries, cut cadence, contact sheets, and visual feature extraction (FFmpeg `scdet` fallback when PySceneDetect is absent). |
| Audio Sync Analysis | Librosa / FFmpeg Audio | `cineforge/engine/reference_analysis/audio_analysis/` | Tempo/BPM, beat grid, energy buildup, drop detection, and cut-to-beat synchronization scoring. |
| Research & Validation | Research Engine + LLMs | `cineforge/engine/research/` | Dual ranking, comment taxonomy classification, comparative pattern mining, principle synthesis, benchmark testing, and quality gates. |
