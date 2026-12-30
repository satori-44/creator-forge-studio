---
name: viral-edit-intelligence
description: Discover, study, compare, and learn from exceptional cinematic editors, comparative edits, audio-visual synchronization, and audience reactions to build a validated, evidence-backed editing intelligence database for CINEFORGE.
version: 1.0.0
owner: CINEFORGE / INTELLIGENCE
agent: viral-edit-intelligence-researcher
---

# VIRAL EDIT INTELLIGENCE

## 1. Mission
Build and continuously maintain an evidence-backed understanding of exceptional cinematic editing techniques by studying high-performing editors, their strongest videos, comparable ordinary/weak/experimental edits, musical structure, and audience reactions.

Discover:
- Who produces exceptional edits consistently.
- Which individual edits perform best and why.
- What recurring techniques appear across independent creators vs. niche/editor-specific signatures.
- How editors structure narrative, synchronize visuals with music, and generate emotional impact.
- What viewers appreciate, criticize, request, and remember.
- Which principles transfer reliably to unseen editing projects.

The objective is **not** to copy existing edits. The objective is to extract underlying creative principles into an independent, benchmark-tested editing intelligence system.

## 2. Architecture (Replaceable Providers)
1. **API Anything** (`engine/acquisition/api_anything/`): permitted public discovery and metadata read operations.
2. **TikTok Data Provider** (`engine/acquisition/tiktok/`): Research API (when eligible), owned-account Business API, authorized providers, and manual submission fallback.
3. **Comment Provider** (`engine/acquisition/comments/`): paginated permitted audience feedback with PII scrubbing.
4. **yt-dlp** (`engine/acquisition/ytdlp/`): policy-gated authorized media acquisition with SHA-256 verification and provenance ledger.
5. **VideoRAG** (`engine/reference_analysis/videorag/`): ~30-second contextual segmentation, visual descriptions, speech transcripts, and cross-video retrieval (commercial licensing guard against ImageBind).
6. **PySceneDetect + FFmpeg** (`engine/reference_analysis/shot_detection/`, `frame_extraction/`): frame-accurate shot boundaries, cut cadence, contact sheets, and media conversion.
7. **Visual & Audio Analysis** (`engine/reference_analysis/visual_analysis/`, `audio_analysis/`): hooks, pacing, transitions, motion/speed cues, BPM, beat grids, buildups, drops, and beat-sync scoring.
8. **Research & Validation Engine** (`engine/research/`): multi-stage discovery, dual ranking, comparative cohorts, audience taxonomy, pattern extraction, principle synthesis, validation state machine, benchmark testing, and quality gates.
9. **Versioned Knowledge Store** (`intelligence/`): immutable versioned records and dated performance snapshots.

## 3. Research Procedure
1. **Identify Editing Niches**: search across 18 configurable editing niches using varied query families (editing terminology, music genre, movie genre, character archetypes, techniques, sounds, hashtags).
2. **Discover Creators**: identify creators via repeated appearances in high-quality references; never rank solely by follower count.
3. **Discover & Rank Individual Edits**: evaluate individual videos using configurable weighted scoring (reach-normalized engagement 20%, shares 20%, comments 15%, creative editing quality 20%, storytelling 15%, musical sync 10%) plus longitudinal snapshots.
4. **Build Comparative Cohorts**: every batch must include exceptional, ordinary, weak, experimental, and emerging-creator edits, plus same-sound and same-niche comparisons.
5. **Acquire Permitted Data & Media**: run permission policy checks first; record full provenance and SHA-256 checksums; fall back to metadata/supplied assets when downloads are prohibited.
6. **Analyze Video & Audio at Two Granularities**: VideoRAG for narrative context + PySceneDetect/FFmpeg for frame-accurate shots + audio analysis for beats/drops.
7. **Analyze Audience Intelligence**: classify comments across emotional, creative appreciation, narrative, behavioral, and negative dimensions; account for sarcasm, slang, spam, and sample size; strip PII.
8. **Extract Comparative Patterns**: measure prevalence in exceptional edits vs. ordinary/weak edits; never promote isolated observations or weak-edit false positives.
9. **Generate & Validate Principles**: route every principle through `OBSERVED -> PROPOSED -> EVIDENCE_REVIEW -> CROSS_CREATOR_COMPARISON -> BENCHMARK_TEST -> APPROVED/REJECTED -> VERSIONED_KNOWLEDGE`.
10. **Emit Run Artifacts & Enforce Quality Gates**: generate all 10 required output files and pass every quality gate before updating downstream guidance.

## 4. Required Run Outputs
Every run writes to its run directory:
1. `research_manifest.json`
2. `creator_profiles.json`
3. `reference_video_catalog.json`
4. `engagement_metrics.json`
5. `audience_insights.json`
6. `video_analysis.json`
7. `shot_analysis.json`
8. `editing_patterns.json`
9. `editing_principles.json`
10. `research_report.md`

## 5. Integration with CINEFORGE Creative Director
Expose approved principles, style profiles, pacing and music-sync strategies, audience insights, known mistakes, and style exceptions via `CreativeDirectorBridge`. Creative Director treats these as evidence-backed guidance evaluated against the specific movie and music, never compulsory rules.
