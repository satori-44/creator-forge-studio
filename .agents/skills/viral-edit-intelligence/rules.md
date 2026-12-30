# Operational Rules — VIRAL-EDIT-INTELLIGENCE

1. **Traceability Mandatory**: Every creator, reference video, shot observation, comment insight, pattern, and principle must carry immutable source IDs and timestamps.
2. **Comparative Evidence Mandatory**: Never infer causality from viral hits alone. Compare pattern lift against ordinary and weak edits before proposing a principle.
3. **Dual Granularity Mandatory**: VideoRAG (~30s contextual segments) must always be paired with frame-accurate shot boundaries (PySceneDetect / FFmpeg).
4. **Commercial Licensing Guard**: VideoRAG's upstream ImageBind encoder is non-commercial. Commercial runs must select a commercially licensed multimodal encoder (e.g., OpenCLIP Apache-2.0 / SigLIP Apache-2.0).
5. **Provider Abstraction Mandatory**: Never hard-code an unofficial TikTok endpoint. Route discovery and comments through replaceable provider adapters with manual fallback.
6. **Permission Before Acquisition**: `yt-dlp` may run only after `PermissionPolicy` approves the URL, extractor, and acquisition purpose.
7. **PII Stripping Mandatory**: Scrub handles, emails, URLs with user IDs, and phone numbers from comments prior to dataset persistence.
8. **No Overwrites**: All records under `cineforge/intelligence/` are versioned (`*.vNNNN.json`) or append-only snapshots (`*.jsonl`).
9. **Strict Validation State Machine**: No principle may skip `EVIDENCE_REVIEW`, `CROSS_CREATOR_COMPARISON`, or `BENCHMARK_TEST` on its way to `APPROVED` / `VERSIONED_KNOWLEDGE`.
10. **Fail-Closed Quality Gates**: Any gate failure halts knowledge promotion and records failure reasons in `research_manifest.json`.
