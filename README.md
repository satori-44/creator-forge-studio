# Creator Forge Studio

A **local-first video editing, repurposing, and editing-intelligence workspace** for Windows.

Creator Forge combines a browser-based non-linear editor (React + Vite + FFmpeg) with a local FastAPI backend for multi-track native FFmpeg rendering, AI-assisted clip repurposing, Kokoro TTS voice generation, motion graphics, and **CINEFORGE** — an evidence-backed editing research and creative-direction engine.

> Original source files are never overwritten. Media and project data stay on your machine unless you explicitly publish through an external integration.

---

## Features

- **Studio (Browser NLE)**
  - Multi-file import for video, audio, and images; media bin with search, filters, drag-to-track, and double-click append.
  - Three timeline lanes (`V1` video/image, `A1` audio with waveform, `T1` titles) with drag, trim, split-at-playhead, zoom, and 50-step undo/redo.
  - Live preview with aspect-ratio presets (`16:9`, `9:16`, `1:1`, `4:5`), color filters, and title overlays.
  - Clip inspector for transform, timing/speed, volume/fades, and visual effects.
  - Audio waveform, BPM, beat, and drop analysis with **Auto-Cut to Beat** and Creative Director pacing markers.
  - **Dual render engines**: local native FFmpeg multi-track renderer (via backend) or in-browser FFmpeg WebAssembly fallback.
- **Clip Studio** (`/clip-studio` rail tab, local dashboard on `:8765`)
  - YouTube download via `yt-dlp`, clip detection (Clips AI or local FFmpeg pause detection), and vertical MP4 generation.
  - Local **Kokoro ONNX** text-to-speech (plus optional VoiceStudio bridge), Google Stitch thumbnail generation, HyperFrames/GSAP motion graphics, and FilmCraft assembly.
  - Optional social publishing through Postiz (and an explicit **Prepare for OpenMotion** workflow).
- **Intelligence & AI Lab (CINEFORGE)**
  - Browse creator/video reference databases, shot pacing and beat-sync metrics, and audience comment analysis.
  - Generate structured pacing blueprints from editing archetypes, target emotion, duration, and BPM, and push them directly to the Studio timeline.
  - Run principle-validation benchmarks and export FilmCraft beat markers.
- **Production Pipeline** (optional local CLIs)
  - Stage 1 (`rea-video`): reference video shot-level HTML report and `VIDEO.md`.
  - Stage 2 (`sculta-3d`): Sculta-Pipe script to GLB, preview PNG, and dimensioned SVG.
  - Stage 3 (`effectcraft-cli`): native EffectCraft `.ecproj` composition render to MP4.
- **Projects & Portability**
  - Browser-local autosave (localStorage + IndexedDB), named project library, and portable `.forge.json` edit-decision-list import/export.

---

## Quick Start (Windows)

### Prerequisites

- **Node.js 20 LTS or newer** and npm
- **Python 3.10+** (`py -3` or `python` on PATH)
- **FFmpeg** and **FFprobe** on PATH (required for native render, audio analysis, and local clipping)
- **yt-dlp** on PATH (or installed in the Python venv) for YouTube source downloads

### Run everything (frontend + local backend)

```bat
npm install
start-creator-forge.bat
```

On the first launch, `start-creator-forge.bat` will:

1. Create `clip-studio/.venv` and install `clip-studio/requirements.txt`.
2. Download the Kokoro quantized ONNX model (~89 MB) and voice embeddings (~27 MB) from their official public sources (model binaries are not committed to Git).
3. Start the Unified FastAPI backend at `http://127.0.0.1:8765`.
4. Start the Vite frontend (normally `http://localhost:5173`).

Open the Vite URL in Chrome or Edge.

### Frontend-only mode

If you only want the browser editor without Python services:

```powershell
npm install
npm run dev
```

In **Settings**, set the render mode to **WebAssembly (`wasm`)**. Browser WASM rendering processes the `V1` lane sequentially (H.264/AAC) and loads the FFmpeg core from the unpkg CDN on first render.

### Optional integrations

| Feature | Setup |
| --- | --- |
| Motion graphics (HyperFrames / GSAP) & Stitch thumbnails | `cd clip-studio && npm install` |
| Pipeline CLIs (`rea-video`, `sculta-3d`) | Run `setup-pipeline-tools.bat` |
| EffectCraft (`effectcraft-cli`) | Install from [official Windows releases](https://github.com/storytold/effectcraft/releases) (detected on PATH or standard install folders) |
| Clips AI, Postiz, Google Stitch, VoiceStudio, FilmCraft | Configure credentials/paths inside Clip Studio (stored locally in `clip-studio/data/config.json`, which is git-ignored) |

The OpenMotion skill reference is included at `.agents/skills/openmotion/SKILL.md`. It only contains workflow instructions for agents and does not connect to any cloud service by itself.

---

## Project Structure

```text
.
├── src/                    # React + TypeScript Studio UI (NLE, Intelligence, AI Lab, Projects, Settings)
├── public/                 # Icons and static assets
├── clip-studio/            # Unified FastAPI backend + Clipforge repurposing dashboard
│   ├── app/                # API routes, native FFmpeg engine, intelligence bridge, pipeline runners
│   ├── static/             # Embedded Clip Studio & Pipeline HTML/JS dashboards
│   ├── models/kokoro/      # Local TTS configs (model weights downloaded on demand)
│   ├── download_kokoro.py  # Resumable model downloader
│   └── download_voices.py  # Resumable voice-embedding downloader
├── cineforge/              # CINEFORGE Python engine (acquisition, analysis, research, validation)
│   ├── engine/             # Core analysis & research subpackages
│   ├── intelligence/       # Local JSON research store (downloaded media excluded from git)
│   ├── docs/               # Editing philosophy & principles documentation
│   └── workflows/          # Runnable research pipeline scripts
├── free-assets/            # CC0 EffectCraft transition & FilmCraft effect preset packs
├── docs/TOOL_MAP.md        # Complete architecture, endpoint, and feature map
├── start-creator-forge.bat # One-click Windows launcher (backend + frontend)
└── setup-pipeline-tools.bat# Optional pipeline CLI installer
```

For a deep dive into every panel, API endpoint, and Python module, see [`docs/TOOL_MAP.md`](docs/TOOL_MAP.md).

---

## Privacy & Data Safety

- Source media stays local. The browser renderer only uploads files to `127.0.0.1` (your own machine) for native rendering.
- API keys and tokens entered in Clip Studio are written only to `clip-studio/data/config.json`, which is excluded from Git. Public config responses mask saved secrets.
- External requests happen only when you use optional features (YouTube downloads via `yt-dlp`, Google Stitch, Postiz publishing, OpenMotion prep, or VLM-backed reference analysis).

## Known Limitations & Roadmap

- **Browser WASM rendering** concatenates the `V1` sequence and does not composite overlays, mix `A1` audio, or render transitions. Use the **native** render engine (with the local backend running) for multi-track compositing and audio mixing.
- Browser storage quotas can limit large projects. Export `.forge.json` backups and keep original media available.
- Planned next steps: desktop shell (Tauri/Electron) with native FFmpeg service, proxy media cache, background render queue, relinking UI, and richer multi-track effects.

## License & Third-Party Notices

This project is released under the [MIT License](LICENSE).

Bundled or integrated third-party components retain their own licenses:

- **FFmpeg / FFmpeg.wasm** — LGPL/GPL (used via binary/CLI or CDN WASM build).
- **yt-dlp** — Unlicense.
- **Kokoro ONNX model weights** — Apache-2.0 (downloaded from the upstream Hugging Face / GitHub releases).
- **EffectCraft, FilmCraft, rea-video, Sculta (`sculta-3d`)** — external tools/projects installed separately; Sculta is licensed GPL-3.0-or-later and is not bundled in this repository. Their `.ecproj` / `.fcproj` integrations call locally installed CLIs.
