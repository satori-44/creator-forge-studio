# Creator Forge Studio — Complete Tool & Functionality Map

A unified, local-first video production, repurposing, and viral-edit intelligence suite running on Windows.

---

## 1. System Architecture

```mermaid
flowchart LR
  subgraph Frontend["Frontend — React + Vite (:5173)"]
    Studio["Studio NLE (Timeline, Preview, Inspector)"]
    IntelUI["Intelligence Panel"]
    AILab["AI Lab (Creative Director)"]
    Embed["Clip Studio & Pipeline iframes"]
    ProjSet["Projects & Settings"]
  end

  subgraph BrowserStore["Browser Local Storage"]
    LS["localStorage (Autosave & Project Library)"]
    IDB["IndexedDB (Imported Source Media)"]
    WASM["FFmpeg WebAssembly (In-Browser Render)"]
  end

  subgraph Backend["Unified FastAPI Backend (:8765)"]
    ClipAPI["Clip Studio API (yt-dlp, Clips AI, Kokoro, Motion, FilmCraft)"]
    PipeAPI["Production Pipeline API (rea-video, Sculta, EffectCraft)"]
    IntelAPI["CINEFORGE Intelligence API (/api/intelligence/*)"]
    StudioAPI["Native Studio Engine (/api/studio/*)"]
  end

  subgraph Engine["CINEFORGE Python Engine (cineforge/)"]
    Acq["Acquisition & Provenance"]
    RefAn["Reference Analysis (Shots, Audio, Visual, VideoRAG)"]
    Res["Research, Ranking, Patterns, Principles, Benchmarks"]
    DB["Local Intelligence Store (JSON + Media)"]
  end

  Frontend <--> BrowserStore
  Frontend <-->|"HTTP / FormData"| Backend
  IntelAPI <--> Engine
  StudioAPI -->|"Native FFmpeg"| NativeOut["Rendered MP4s & Beat Analysis"]
```

---

## 2. Entry Points & Launchers

| File / Command | Purpose |
| --- | --- |
| `start-creator-forge.bat` | Creates `clip-studio/.venv` (first run), launches Unified FastAPI backend on `http://127.0.0.1:8765`, and starts Vite frontend on `http://localhost:5173`. |
| `setup-pipeline-tools.bat` | Installs optional Stage 1 (`rea-video` into `.venv`) and Stage 2 (`sculta-3d` globally via npm). |
| `npm run dev` / `npm run build` | Runs or builds the React 19 + TypeScript + Vite frontend (`package.json`). |
| `free-assets/install-free-assets.ps1` | Installs CC0 EffectCraft transition presets (12) and FilmCraft effect presets (6). |

---

## 3. Frontend Workspace Map (`src/`)

Entry: `src/App.tsx` (deep-linkable via `?tab=<TabName>`).

### Left Navigation Rail (7 Top-Level Views)

1. **Studio** (also filters Media bin via **Media**, **Audio**, **Graphics** sub-tabs)
   - **Media Bin**: Multi-file import (Video, Audio, Image), search, type filtering, drag-to-track, double-click append, and automatic audio waveform + BPM/beat/drop analysis on audio import via `/api/studio/analyze-audio`.
   - **Preview Monitor**: Live HTML5 video/audio playback synced to playhead, real-time CSS filter preview (brightness, contrast, saturation), title overlay preview, and aspect-ratio presets (`16:9`, `9:16`, `1:1`, `4:5`).
   - **3-Lane Timeline**:
     - `V1` (Video/Image lane), `A1` (Audio lane with waveform), `T1` (Title overlay lane).
     - Drag to move, trim left/right edges, zoom in/out, playhead scrubbing, split at playhead, undo/redo (50-step stack).
     - **Creative Director Blueprint Overlay**: Displays pacing markers (`opening`, `anticipation`, `drop`, `flash`, `ending`) directly on the timeline.
     - **Auto-Cut to Beat**: Automatically slices/arranges V1 clips to detected audio beats/drops, with optional single-frame drop flashes.
   - **Clip Inspector (3 Sub-Tabs)**:
     - **Transform**: Start time, duration, source-in, playback speed, title text/size/color/vertical alignment (`top`, `center`, `bottom`).
     - **Effects**: Brightness, contrast, saturation sliders.
     - **Audio**: Clip volume, fade-in, fade-out.
   - **Dual Render Engine**:
     - **Native FFmpeg (`native`)**: Uploads timeline spec + source files to `/api/studio/render-native` for multi-track video/audio mixing, color grading, titles, and drop flashes.
     - **FFmpeg WebAssembly (`wasm`)**: Client-side sequential V1 MP4 render (H.264/AAC) with selectable resolution (`1080p`, etc.) and FPS (`24`, `30`, `60`).

2. **Intelligence** (`src/components/IntelligencePanel.tsx`)
   - **Library**: Browse reference videos, filter by creator/query/local MP4 availability, inspect shot/BPM/beat-sync/drop metrics, preview video, import reference directly into the Studio media bin, and run audience comment analysis.
   - **Creators**: View tracked creators, engagement stats, and computed craft signatures (median CPM, shot length, opening/ending holds, beat-sync ratio).
   - **Discover**: Launch background TikTok/URL discovery & acquisition jobs by handles, URLs, and categories.
   - **Benchmark**: Execute validation benchmarks across editing principles and inspect pass rates, win rates, and corpus medians.

3. **AI Lab — Creative Director** (`src/components/CreativeDirectorPanel.tsx`)
   - **Blueprint Generator**: Choose an editing archetype, target emotion, duration, BPM, and drop timestamps to generate a structured pacing blueprint.
   - **Apply to Studio**: Pushes ratio, FPS, duration, and timeline markers directly into the Studio NLE.
   - **Export FilmCraft Markers**: Writes a `beat-timeline.jsonl` marker file via `/api/intelligence/export/filmcraft-markers`.
   - **Principles & Philosophy**: Read approved CINEFORGE editing principles and full philosophy documentation.

4. **Clip Studio** (iframe -> `http://127.0.0.1:8765`)
   - Embedded Clipforge repurposing dashboard: YouTube info/download, clip detection (Clips AI or FFmpeg pause detection), vertical MP4 rendering, Google Stitch thumbnails, HyperFrames motion renders, Kokoro/VoiceStudio TTS, FilmCraft assembly, OpenMotion prep, and Postiz publishing.

5. **Pipeline** (iframe -> `http://127.0.0.1:8765/studio-pipeline`)
   - 3-stage local production pipeline:
     - **Stage 1 (`rea-video`)**: Reference video shot-level HTML report + `VIDEO.md`.
     - **Stage 2 (`sculta-3d`)**: Strict-mode Sculta-Pipe 3D script -> GLB, preview PNG, dimensioned SVG.
     - **Stage 3 (`effectcraft-cli`)**: Native `.ecproj` composition render -> MP4.

6. **Projects**
   - Save current timeline to browser Project Library (`creator-forge-projects-v1`), load/delete saved projects, export portable `.forge.json` EDL files, and import `.forge.json` files.

7. **Settings**
   - Live health check against `http://127.0.0.1:8765/api/health`, default render mode (`native` vs `wasm`), export resolution/FPS, drop-flash toggle, and storage status.

### Studio Keyboard Shortcuts

| Key | Action |
| --- | --- |
| `Space` | Play / Pause |
| `S` | Split selected clip at playhead |
| `Delete` / `Backspace` | Delete selected clip |
| `J` / `K` / `L` | Step back 1s / Pause / Step forward 1s |
| `Ctrl+Z` / `Ctrl+Y` (or `Ctrl+Shift+Z`) | Undo / Redo timeline edits |

---

## 4. Unified Backend API Map (`clip-studio/app/`)

Served by `uvicorn app.server:app --app-dir clip-studio --host 127.0.0.1 --port 8765`.

### Core Modules (`clip-studio/app/`)

| Module | Responsibility |
| --- | --- |
| `server.py` | FastAPI app, static UIs (`/` and `/studio-pipeline`), mounts `intelligence` & `studio_engine` routers, Clip Studio & Pipeline endpoints. |
| `studio_engine.py` | Native FFmpeg multi-track renderer (`/api/studio/render-native`), audio beat/drop/waveform analyzer (`/api/studio/analyze-audio`), rendered file serving. |
| `intelligence.py` | REST bridge to `cineforge/` (`/api/intelligence/*`) for overview, creators, videos, comments, discovery jobs, briefs, FilmCraft export, and benchmarks. |
| `pipeline.py` | Local CLI runners for `rea-video`, `sculta-3d`, and `effectcraft-cli`, plus artifact serving. |
| `engines.py` | YouTube download (`yt-dlp`), clip detection (Clips AI / FFmpeg silence-pause), vertical MP4 rendering. |
| `audio.py` | Local Kokoro ONNX TTS (`clip-studio/models/kokoro/`) and optional VoiceStudio bridge. |
| `motion.py` | HyperFrames motion-graphics rendering (`clip-studio/package.json`). |
| `stitch.py` | Google Stitch thumbnail generation (`clip-studio/stitch_bridge.mjs`). |
| `filmcraft.py` | FilmCraft CLI detection and project assembly. |
| `postiz.py` | Postiz integration listing, media upload (also used by OpenMotion prep), and social publishing. |
| `jobs.py` / `config.py` / `util.py` | Background job state tracking, local JSON config persistence, and shared helpers. |

### Endpoint Groups

- **Health & Config**: `GET /api/health`, `GET/POST /api/config`, `POST /api/config/test-{postiz,stitch,voicestudio,filmcraft}`
- **Clip Studio Media & Jobs**: `POST /api/video/info`, `POST /api/jobs/generate`, `GET /api/jobs`, `GET /api/jobs/{job_id}`, `GET /api/clips/{job_id}`, `GET /api/media/{job_id}/...`
- **Audio, Motion, Thumbnails, Assembly, Publish**: `GET /api/audio/{status,files,kokoro/download-status}`, `POST /api/audio/{speech,kokoro/install-into-voicestudio}`, `POST /api/motion/render`, `POST /api/thumbnails/generate`, `GET /api/filmcraft/status`, `POST /api/filmcraft/assemble`, `POST /api/openmotion/prepare`, `GET /api/postiz/integrations`, `POST /api/publish`
- **Production Pipeline**: `GET /api/pipeline/tools`, `POST /api/pipeline/{rea-video,sculta,effectcraft}`, `GET /api/pipeline/artifact/{kind}/{run_id}/{filename}`
- **CINEFORGE Intelligence (`/api/intelligence/*`)**: `GET /overview`, `GET /creators`, `GET /videos`, `GET /videos/{ref_id}`, `GET /media/{creator}/{filename}`, `GET /thumbnails/{filename}`, `GET /principles`, `POST /discover`, `POST /analyze-upload`, `POST /creative-director/brief`, `POST /export/filmcraft-markers`, `GET/POST /videos/{ref_id}/comments(/analyze)`, `POST /benchmark/run`
- **Studio Native Engine (`/api/studio/*`)**: `POST /analyze-audio`, `POST /render-native`, `GET /renders/{filename}`

---

## 5. CINEFORGE Intelligence Engine (`cineforge/`)

Evidence-backed viral editing research, reference analysis, and principle validation system.

### Engine Subpackages (`cineforge/engine/`)

- **`common/`**: Pydantic/dataclass models (`models.py`), JSON schema validator (`schema_validator.py`), versioned local JSON storage (`storage.py`).
- **`acquisition/`**:
  - `tiktok/` — Discovery agent & metadata providers.
  - `ytdlp/` — Authorized reference video downloader.
  - `api_anything/` — Generic external API adapter.
  - `comments/` — Audience comment ingestion provider.
  - `permissions/` & `provenance/` — Authorization policy checks and SHA-256 provenance ledger.
- **`reference_analysis/`**:
  - `shot_detection/` — Cut/shot boundary & pacing detector.
  - `audio_analysis/` — BPM, beat-sync ratio, and drop anticipation analyzer.
  - `frame_extraction/` & `visual_analysis/` — Frame sampling and visual technique detection.
  - `videorag/` — VideoRAG semantic retrieval adapter.
- **`research/`**:
  - `discovery/`, `creator_ranking/`, `video_ranking/`, `engagement/` — Creator & video scoring and tiering.
  - `comments/` — Audience sentiment, technique-praise, and sarcasm filtering.
  - `pattern_extraction/` & `principle_generation/` — Cross-creator pattern mining and formal principle synthesis.
  - `validation/` — Quality gates, principle validator, and benchmark runner.
  - `creative_director_bridge.py` — Converts validated principles and archetypes into Studio blueprints and FilmCraft JSONL markers.

### Data, Docs, Workflows & Agents

- **`cineforge/intelligence/`**: Local versioned JSON database (`creators/`, `editing_patterns/`, `editing_principles/`, `audience_insights/`, etc.).
- **`cineforge/docs/`**: `CINEFORGE_EDITING_PHILOSOPHY.md` and `CINEFORGE_EDITING_PRINCIPLES.md`.
- **`cineforge/workflows/viral-edit-research/`**: 12 runnable Python pipeline scripts (`run_pipeline.py`, `run_tiktok_discovery_agent.py`, `discover_creators.py`, `discover_edits.py`, `collect_metadata.py`, `acquire_references.py`, `analyze_references.py`, `analyze_comments.py`, `extract_patterns.py`, `generate_principles.py`, `validate_knowledge.py`, `fetch_with_api_anything.py`).
- **`cineforge/agents/`**: Agent specs for `tiktok-discovery-acquisition-agent` and `viral-edit-intelligence-researcher`.
- **`cineforge/skills/viral-edit-intelligence/`**: Skill rules, JSON schemas (9 schemas), reference guides, sample datasets, and 6 pytest suites (`tests/`).

---

## 6. Workspace Assets & Agent Skills

- **Free Preset Packs (`free-assets/`)**: CC0 EffectCraft transitions (`effectcraft/transitions.json`) and FilmCraft color/effect presets (`filmcraft/effect-presets.json`). Install with `free-assets/install-free-assets.ps1`.
- **Workspace Agent Skills (`.agents/skills/`)**:
  - `openmotion/SKILL.md` — OpenMotion / OpenGame cloud MCP workflow instructions.
  - `viral-edit-intelligence/SKILL.md` — CINEFORGE editing intelligence research skill.
  - `earshot/`, `real-sfx/`, `real-sound/` — optional agent workflows for sound design and soundtrack QA (require separately installing the corresponding CLI packages into `clip-studio/.venv`).
