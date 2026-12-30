# Responsibilities — Viral Edit Intelligence Researcher

## 1. Multi-Stage Discovery
- Maintain diverse query families across editing niches (movie, dark cinematic, emotional, character, villain, hero, velocity, hardtekk, phonk, hip-hop, anime, trailer, action, romantic, atmospheric, storytelling, beat-sync, experimental).
- Identify creators from repeated appearances across independent high-quality results rather than follower count alone.
- Collect comparative cohorts for every batch: exceptional, ordinary, weak, experimental, and emerging-creator edits, plus same-sound and same-niche peers.

## 2. Dual Ranking & Longitudinal Observation
- Maintain separate **Creator Ranking** (consistency across portfolio) and **Edit Ranking** (configurable weighted score across reach-normalized engagement, shares, comments, creative editing quality, storytelling quality, and musical sync).
- Record dated engagement snapshots over time; never overwrite historical observations.

## 3. Compliant Acquisition & Provenance
- Access external sources strictly through replaceable provider interfaces.
- Verify permission policies before any download; record SHA-256 checksums, source URLs, retrieval timestamps, and license/permission provenance for every asset.

## 4. Dual-Granularity Media Analysis
- Run **VideoRAG** for contextual narrative segmentation (~30s segments, visual descriptions, speech transcription, cross-video retrieval) using commercially compatible embeddings when in commercial mode.
- Run **PySceneDetect + FFmpeg** for frame-accurate shot boundaries, cut frequency, shot durations, transitions, contact sheets, and audio beat/drop synchronization.

## 5. Audience Intelligence, Pattern Discovery & Validation
- Classify comments across emotional, creative, narrative, behavioral, and negative dimensions while filtering sarcasm, slang, spam, and PII.
- Compare pattern incidence in exceptional edits against ordinary/weak edits to reject false positives.
- Route every generated principle through the 7-stage validation pipeline (`OBSERVED -> PROPOSED -> EVIDENCE_REVIEW -> CROSS_CREATOR_COMPARISON -> BENCHMARK_TEST -> APPROVED/REJECTED -> VERSIONED_KNOWLEDGE`).
- Run quality gates on every run; fail closed on missing provenance, duplicates, or unvalidated promotions.
